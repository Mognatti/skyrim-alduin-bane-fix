"""Builds data/AlduinsBaneFix.esp and every variant of the patch plugins (all ESL-flagged).

Run: python3 tools/build_esp.py [--mods path/to/plugins]
The patches are only rebuilt with --mods: they carry copies of records from Skyrim.esm and the mods in
SOURCES, so that folder (searched recursively) must have those plugins.
"""
import pathlib
import struct
import sys
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ESL = 0x200
COMPRESSED = 0x40000
USE_INVENTORY = 0x100
"""Template flag: outfit and items come from the template."""

QUEST = 0x01000800
"""ABF_Quest: start-game-enabled quest that runs ABF_Main. Master index 1, because the plugin has one master."""

FIRE_RAIN = 0x0E9AC7
VISION_DRAGONS = (0x044245, 0x101E6E)
"""MQ206Dragon (the one Gormlaith kills) and MQ206Dragon4."""

SKYRIM = 'Skyrim.esm'
THUUM = 'DragonsUseThuum.esp'
BREATH = 'betterdragonbreath24.esp'
WAR = 'DragonWar.esp'
MELEE = 'betterdragonmelee.esp'
RACES = 'Dragon Races of Skyrim.esp'
THUUM_WAR = 'DragonsUseThuum - Dragon War Patch.esp'
SOURCES = (SKYRIM, THUUM, BREATH, WAR, MELEE, THUUM_WAR)


def field(kind, data):
    """One record field."""
    return kind.encode() + struct.pack('<H', len(data)) + data


def zstring(text):
    """Null-terminated string."""
    return text.encode('cp1252') + b'\0'


class Record:
    """A record with its fields, FormIDs already in the new plugin's master order."""

    def __init__(self, kind, form_id, fields, version=44):
        self.kind, self.form_id, self.fields, self.version = kind, form_id, fields, version

    def get(self, kind):
        """First field of a kind."""
        return next(data for k, data in self.fields if k == kind)

    def patch(self, kind, offset, data):
        """Overwrites bytes inside the first field of a kind."""
        for i, (k, old) in enumerate(self.fields):
            if k == kind:
                self.fields[i] = k, old[:offset] + data + old[offset + len(data):]
                return
        raise KeyError(kind)

    def pack(self):
        """Record bytes, uncompressed."""
        body = b''.join(field(k, d) for k, d in self.fields)
        return self.kind.encode() + struct.pack('<IIIIHH', len(body), 0, self.form_id, 0, self.version, 0) + body


class Source:
    """Read-only plugin that records are copied from."""

    FORM_AT_START = {'SNAM', 'INAM', 'VTCK', 'TPLT', 'RNAM', 'SPLO', 'ANAM', 'ATKR', 'PRKR', 'CNAM', 'ZNAM',
                     'CSCR', 'DOFT', 'SOFT', 'DPLT'}
    NO_FORM = {'EDID', 'OBND', 'ACBS', 'SPCT', 'PRKZ', 'AIDT', 'DATA', 'DNAM', 'NAM5', 'NAM6', 'NAM7', 'NAM8',
               'QNAM', 'ATKE'}

    def __init__(self, path):
        self.name, self.data = path.name, path.read_bytes()
        size, = struct.unpack_from('<I', self.data, 4)
        self.start = 24 + size
        self.masters = [d[:-1].decode('cp1252') for k, d in self.fields(self.data[24:self.start]) if k == 'MAST']

    @staticmethod
    def fields(data):
        """Splits record data into (kind, bytes)."""
        out, pos = [], 0
        while pos < len(data):
            size, = struct.unpack_from('<H', data, pos + 4)
            out.append((data[pos:pos + 4].decode('latin1'), data[pos + 6:pos + 6 + size]))
            pos += 6 + size
        return out

    def owner(self, form_id):
        """(plugin that owns the FormID, local ID)."""
        return (self.masters + [self.name])[min(form_id >> 24, len(self.masters))], form_id & 0xFFFFFF

    def find(self, kind, owner, local):
        """Raw (FormID, version, fields) of a record in a top group without subgroups."""
        pos = self.start
        while pos < len(self.data):
            size, = struct.unpack_from('<I', self.data, pos + 4)
            if self.data[pos + 8:pos + 12] == kind.encode():
                at = pos + 24
                while at < pos + size:
                    length, flags, form_id, _, version, _ = struct.unpack_from('<IIIIHH', self.data, at + 4)
                    if self.owner(form_id) == (owner, local):
                        body = self.data[at + 24:at + 24 + length]
                        return form_id, version, self.fields(zlib.decompress(body[4:]) if flags & COMPRESSED else body)
                    at += 24 + length
            pos += size
        raise KeyError(f'{local:06X} is not in {self.name}')

    def move(self, data, offset, masters):
        """Moves the FormID at an offset to the new master order, adding the master it needs."""
        form_id, = struct.unpack_from('<I', data, offset)
        if form_id in (0, 0xFFFFFFFF):
            return data
        owner, local = self.owner(form_id)
        if owner not in masters:
            masters.append(owner)
        return data[:offset] + struct.pack('<I', masters.index(owner) << 24 | local) + data[offset + 4:]

    def npc(self, local, masters):
        """Copy of a Skyrim.esm NPC with its FormIDs moved to the new master order."""
        _, version, fields = self.find('NPC_', SKYRIM, local)
        for i, (kind, data) in enumerate(fields):
            if kind == 'ATKD':
                fields[i] = kind, self.move(self.move(data, 8, masters), 28, masters)
            elif kind in self.FORM_AT_START:
                fields[i] = kind, self.move(data, 0, masters)
            elif kind not in self.NO_FORM:
                raise ValueError(f'{kind} not handled')
        return Record('NPC_', local, fields, version)

    def effect(self, local, masters):
        """Copy of a Skyrim.esm magic effect without script or conditions, FormIDs moved like npc()."""
        forms = {'MDOB': lambda d: (0,), 'KWDA': lambda d: range(0, len(d), 4), 'SNDD': lambda d: range(4, len(d), 8),
                 'DATA': lambda d: (8, 24, 32, 36, 72, 76, 92, 96, 100, 108, 116, 120, 124, 128, 132, 136)}
        _, version, fields = self.find('MGEF', SKYRIM, local)
        for i, (kind, data) in enumerate(fields):
            if kind not in (*forms, 'EDID', 'FULL', 'KSIZ', 'DNAM'):
                raise ValueError(f'{kind} not handled')
            for offset in forms.get(kind, lambda d: ())(data):
                data = self.move(data, offset, masters)
            fields[i] = kind, data
        return Record('MGEF', local, fields, version)


class Plugin:
    """Writes an ESL-flagged plugin."""

    def __init__(self, description, masters, records):
        self.description, self.masters, self.records = description, masters, records

    def write(self, path):
        """Writes the file, one top group per record kind."""
        groups, kinds = b'', sorted({r.kind for r in self.records})
        for kind in kinds:
            body = b''.join(r.pack() for r in sorted(self.records, key=lambda r: r.form_id) if r.kind == kind)
            groups += b'GRUP' + struct.pack('<I4sIHHI', 24 + len(body), kind.encode(), 0, 0, 0, 0) + body
        head = [('HEDR', struct.pack('<fII', 1.7, len(self.records) + len(kinds), 0x801)), ('CNAM', zstring('Mognatti')),
                ('SNAM', zstring(self.description))]
        for master in self.masters:
            head += [('MAST', zstring(master)), ('DATA', struct.pack('<Q', 0))]
        body = b''.join(field(k, d) for k, d in head)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'TES4' + struct.pack('<IIIIHH', len(body), ESL, 0, 0, 44, 0) + body + groups)
        print(path.relative_to(ROOT), self.masters)


class CorePlugin(Plugin):
    """AlduinsBaneFix.esp: only the quest that runs the script."""

    SCRIPT = b'ABF_Main'

    def __init__(self):
        script = struct.pack('<hhHH', 5, 2, 1, len(self.SCRIPT)) + self.SCRIPT + struct.pack('<BHBHHH', 0, 0, 2, 0, 0, 0)
        quest = Record('QUST', QUEST, [('EDID', zstring('ABF_Quest')), ('VMAD', script),
                                       ('FULL', zstring("Alduin's Bane Fix")),
                                       ('DNAM', struct.pack('<HBBII', 1, 50, 0, 0, 0)), ('NEXT', b''),
                                       ('ANAM', struct.pack('<I', 0))])
        super().__init__("Automatic fixes for the Alduin's Bane quest.", [SKYRIM], [quest])


class FirePatch(Plugin):
    """Dragons Use Thu'um: no fire glow on whatever Alduin's fire hits, and his fire rain at the game's own pace.

    The glow (FireFXShader) crashes the game when it lands on the Time-Wound. Damage, projectiles and
    explosions stay the same.
    """

    HIT_SHADER = 32
    """Offset of the hit shader in the effect's DATA."""
    BREATH_FIRE, FIREBALL, RAIN_SELF, RAIN = 0x940, 0xB88, 0x9B7, 0xB89
    PACE = {RAIN_SELF: [(368, 0.1, 0.2), (387, 0.0, 0.5)], RAIN: [(56, 0.1, 2.0), (272, 0.1, 1.0), (291, 0.0, 2.5)]}
    """Script delays: (offset in VMAD, Thu'um's value, new value)."""

    def __init__(self, sources, base):
        thuum = sources[THUUM]
        masters = thuum.masters + [THUUM]
        """Thu'um's masters come first, so its own records are copied as they are."""
        records = []
        for local in (self.BREATH_FIRE, self.FIREBALL, self.RAIN_SELF, self.RAIN):
            form_id, version, fields = thuum.find('MGEF', THUUM, local)
            records.append(Record('MGEF', form_id, fields, version))
        if base not in masters:
            masters.append(base)
        rain = sources[base].effect(FIRE_RAIN, masters)
        if base == SKYRIM:
            text = sources[BREATH].effect(FIRE_RAIN, [SKYRIM])
            """Skyrim.esm only has string IDs here; Better Dragon Breath has the same texts written out."""
            rain.fields = [(k, text.get(k) if k in ('FULL', 'DNAM') else d) for k, d in rain.fields]
        records.append(rain)
        for record in records:
            if record.get('DATA')[self.HIT_SHADER:self.HIT_SHADER + 4] != bytes(4):
                record.patch('DATA', self.HIT_SHADER, bytes(4))
            for offset, old, new in () if record is rain else self.PACE.get(record.form_id & 0xFFF, ()):
                assert record.get('VMAD')[offset:offset + 4] == struct.pack('<f', old), (hex(record.form_id), offset)
                record.patch('VMAD', offset, struct.pack('<f', new))
        super().__init__("Alduin's Bane Fix: Dragons Use Thu'um fire patch.", masters, records)


class VisionPatch(Plugin):
    """Dragon Races of Skyrim: two dragons of the vision take the new race but not the outfit that is now their body.

    Turning on Use Inventory makes them take the outfit from the same template as the race.
    """

    TEMPLATE_FLAGS = 18
    """Offset of the template flags in ACBS."""

    def __init__(self, sources, first, fourth, after):
        masters = [SKYRIM]
        records = [sources[name].npc(local, masters) for name, local in zip((first, fourth), VISION_DRAGONS)]
        for record in records:
            flags, = struct.unpack_from('<H', record.get('ACBS'), self.TEMPLATE_FLAGS)
            record.patch('ACBS', self.TEMPLATE_FLAGS, struct.pack('<H', flags | USE_INVENTORY))
        masters += [name for name in after if name not in masters]
        """Not all of them are referenced: being masters makes this plugin load after them."""
        super().__init__("Alduin's Bane Fix: visible dragons in the Elder Scroll vision.", masters, records)


class Patches:
    """Every variant of the patches, one per combination of mods the FOMOD can find."""

    FIRE = {'vanilla': SKYRIM, 'war': WAR, 'breath': BREATH}
    FIRE_NAME = 'AlduinsBaneFix - Fire Patch.esp'
    VISION_NAME = 'AlduinsBaneFix - Vision Dragons.esp'

    @staticmethod
    def vision_variants():
        """Yields (folder, plugin of the first dragon, plugin of the fourth, plugins to load after)."""
        winner = {(0, 0): SKYRIM, (1, 0): THUUM, (0, 1): WAR, (1, 1): THUUM_WAR}
        for (thuum, war), plugin in winner.items():
            for melee in (0, 1):
                names = [n for n, on in (('thuum', thuum), ('war', war), ('melee', melee)) if on]
                after = [p for p, on in ((THUUM, thuum), (WAR, war), (MELEE, melee)) if on] + [RACES]
                yield '-'.join(names) or 'vanilla', MELEE if melee else plugin, plugin, after

    @classmethod
    def build(cls, folder):
        """Finds the source plugins and writes all variants."""
        found = {p.name: p for p in folder.rglob('*.es[mp]') if p.name in SOURCES}
        sources = {name: Source(found[name]) for name in SOURCES}
        for variant, base in cls.FIRE.items():
            FirePatch(sources, base).write(ROOT / "optional/Dragons Use Thu'um fire patch" / variant / cls.FIRE_NAME)
        for variant, *plugins in cls.vision_variants():
            VisionPatch(sources, *plugins).write(ROOT / 'optional/Vision dragons patch' / variant / cls.VISION_NAME)


if __name__ == '__main__':
    CorePlugin().write(ROOT / 'data/AlduinsBaneFix.esp')
    if '--mods' in sys.argv:
        Patches.build(pathlib.Path(sys.argv[sys.argv.index('--mods') + 1]))
