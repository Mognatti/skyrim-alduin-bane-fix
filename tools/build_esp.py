"""Builds data/AlduinsBaneFix.esp (ESL-flagged) from scratch.

Run: python3 tools/build_esp.py
"""
import pathlib
import struct

ROOT = pathlib.Path(__file__).resolve().parent.parent
ESL = 0x200

QUEST = 0x01000800
"""ABF_Quest: start-game-enabled quest that runs ABF_Main. Master index 1, because the plugin has one master."""

SKYRIM = 'Skyrim.esm'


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

    def pack(self):
        """Record bytes, uncompressed."""
        body = b''.join(field(k, d) for k, d in self.fields)
        return self.kind.encode() + struct.pack('<IIIIHH', len(body), 0, self.form_id, 0, self.version, 0) + body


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


if __name__ == '__main__':
    CorePlugin().write(ROOT / 'data/AlduinsBaneFix.esp')
