"""Runs data/Scripts/ABF_Main.pex through the ending of the fight.

Run: python3 tests/script_tests.py
"""
import pathlib
import unittest

from pex import Machine, Pex

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / 'data/Scripts/ABF_Main.pex'


class Alias:
    """Quest alias holding an actor."""
    kinds = ('referencealias', 'alias')

    def __init__(self, actor):
        self.getactorref = lambda: actor


class Faction:
    """Faction with no reaction to anyone."""
    kinds = ('faction', 'form')

    def getreaction(self, other):
        return 0


class Actor:
    """Living, hostile actor."""
    kinds = ('actor', 'objectreference', 'form')

    def __init__(self):
        self.disabled = self.ghost = False
        self.aggression = 1.0

    def isdead(self):
        return False

    def isdisabled(self):
        return self.disabled

    def ishostiletoactor(self, other):
        return True

    def getactorvalue(self, name):
        return self.aggression

    def getcombattarget(self):
        return None

    def isflying(self):
        return False

    def isbleedingout(self):
        return True

    def setghost(self, ghost):
        self.ghost = ghost


class Global:
    """Global variable."""
    kinds = ('globalvariable', 'form')

    def __init__(self):
        self.value = 0.0

    def getvalue(self):
        return self.value

    def setvalue(self, value):
        self.value = value


class Quest:
    """MQ206 with the effects of its own ending fragments."""
    kinds = ('quest', 'form')

    def __init__(self, world, done=(), running=True):
        self.world, self.done, self.running, self.completed = world, set(done), running, False

    def isrunning(self):
        return self.running

    def iscompleted(self):
        return self.completed

    def getstagedone(self, stage):
        return stage in self.done

    def getstage(self):
        return max(self.done, default=0)

    def getalias(self, index):
        return Alias(self.world.alduin if index == 61 else None)

    def setstage(self, stage):
        if stage in self.done or not self.running:
            return False
        self.done.add(stage)
        self.world.stages.append((round(self.world.time), stage))
        if stage == 230:
            self.world.alduin.aggression, self.world.block.value = 0.0, 1.0
        elif stage == 220:
            self.completed = True
        elif stage == 240:
            self.world.alduin.disabled, self.world.block.value, self.running = True, 0.0, False
        return True


class World:
    """The game around the script: time, quests, notifications and the panel's files."""

    def __init__(self, stages, running=True):
        self.time, self.next, self.command, self.status = 0.0, 3.0, '0', ''
        self.stages, self.notices = [], []
        self.alduin, self.player, self.block = Actor(), Actor(), Global()
        self.quest = Quest(self, stages, running)
        forms = {0x36193: self.quest, 0x46EF1: Quest(self, running=False), 0xCAF93: self.block,
                 0x44243: Faction(), 0xCDA03: self.player}
        self.script = Machine(Pex(SCRIPT), {
            'game': {'getform': forms.get, 'getformfromfile': lambda form, plugin: None, 'getplayer': lambda: self.player},
            'debug': {'notification': self.notices.append, 'trace': lambda *text: None},
            'utility': {'wait': lambda seconds: None},
            'miscutil': {'fileexists': lambda path: True, 'readfromfile': lambda path: self.command,
                         'writetofile': self._write},
            'self': {'registerforsingleupdate': lambda seconds: setattr(self, 'next', self.time + seconds)}})

    def _write(self, path, text, append, timestamp):
        if 'cmd' in path:
            self.command = text
        else:
            self.status = text
        return True

    def press(self, command):
        """The player uses a panel button."""
        self.command = str(command)

    def run(self, seconds, events=()):
        """Moves time forward; events are (time, function) pairs done by the game or the player."""
        events = sorted(events, key=lambda event: event[0])
        while self.time < seconds:
            self.time = min(seconds, self.next, events[0][0] if events else seconds)
            if events and events[0][0] <= self.time:
                events.pop(0)[1]()
            elif self.next <= self.time:
                self.next = float('inf')
                self.script.call('OnUpdate')
        return self


FIGHT = (5, 10, 15, 20, 32, 35, 40, 42, 50, 52, 60, 70, 80, 90, 100, 120, 140, 160, 180)
BEATEN = (*FIGHT, 200)
FINISH_ESCAPE = 14


class EndingTests(unittest.TestCase):
    """What the script does from Alduin's defeat to the end of the quest."""

    def test_stuck_line_and_stuck_escape(self):
        world = World(BEATEN).run(200)
        self.assertEqual(world.stages, [(30, 230), (30, 220), (147, 240)])
        self.assertTrue(world.quest.completed and world.alduin.ghost)
        self.assertEqual(world.block.value, 0.0)

    def test_stuck_line_then_he_leaves(self):
        world = World(BEATEN)
        world.run(90, [(60, lambda: world.quest.setstage(240))])
        self.assertEqual(world.stages, [(30, 230), (30, 220), (60, 240)])

    def test_normal_ending_is_left_alone(self):
        world = World(FIGHT)
        world.run(120, [(10, lambda: world.quest.setstage(200)), (37, lambda: world.quest.setstage(230)),
                        (37, lambda: world.quest.setstage(220)), (60, lambda: world.quest.setstage(240))])
        self.assertEqual(world.stages, [(10, 200), (37, 230), (37, 220), (60, 240)])
        self.assertEqual(world.notices, [])

    def test_fight_going_on_is_left_alone(self):
        world = World(FIGHT).run(200)
        self.assertEqual((world.stages, world.notices), ([], []))

    def test_quest_is_completed_before_it_stops(self):
        world = World(BEATEN)
        world.run(140, [(5, lambda: world.quest.setstage(230))])
        self.assertEqual([stage for _, stage in world.stages], [230, 220, 240])
        self.assertTrue(world.quest.completed)

    def test_finish_escape_button(self):
        world = World(BEATEN)
        world.run(30, [(7, lambda: world.press(FINISH_ESCAPE)), (16, lambda: world.press(FINISH_ESCAPE))])
        self.assertEqual(world.stages, [(9, 230), (9, 220), (18, 240)])

    def test_finish_escape_button_needs_the_defeat(self):
        world = World(FIGHT)
        world.run(12, [(4, lambda: world.press(FINISH_ESCAPE))])
        self.assertEqual(world.stages, [])
        self.assertEqual(len(world.notices), 1)

    def test_finished_quest_is_left_alone(self):
        world = World((*BEATEN, 220, 230, 240), running=False).run(100)
        self.assertEqual((world.stages, world.notices), ([], []))
        self.assertEqual(world.status, '0;240;0;-1;0')


if __name__ == '__main__':
    unittest.main()
