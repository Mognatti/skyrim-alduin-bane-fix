Scriptname ABF_Main extends Quest
{Automatic fixes for Alduin's Bane (MQ206) and the bridge to the SKSE Menu Framework panel.
 Skyrim.esm forms: MQ206 0x36193, MQ304 0x46EF1, MQAlduinIgnoreDragonrend 0xCAF93, PlayerFaction 0xDB1,
 MQ206AlduinFaction 0x44243, landing marker 0xCDA03. White Hearth.esp: a107FACTWHAll 0x403D0E.
 MQ206 aliases: 55 Dragon1, 57 AncientAlduin, 61 Alduin.
 The panel (AlduinsBaneFix.dll) writes a command to ABF_cmd.txt and reads ABF_status.txt, "phase;stage;global;hostile;target".
 Phases: 0 outside the quest, 1 vision (stages 20 to 99), 2 fight (stages 100 to 239).}

Int tickA = 0   ; first dragon (3 s ticks)
Int tickB = 0   ; past Alduin not landing
Int tickE = 0   ; Alduin beaten, last line stuck (200 without 230)
Int tickF = 0   ; Alduin not leaving after stage 230
Int tickG = 0   ; tries in a row to make Alduin hostile


Event OnInit()
	RegisterForSingleUpdate(2.0)
EndEvent

Bool Function SafeToResetGlobal()
{False while the quests set MQAlduinIgnoreDragonrend on purpose: Sovngarde (MQ304) and Alduin leaving (230 to 240).}
	Quest q = Game.GetForm(0x36193) as Quest
	Quest q4 = Game.GetForm(0x46EF1) as Quest
	Bool ok = True
	If q4.IsRunning()
		ok = False
	EndIf
	If q4.IsCompleted()
		ok = False
	EndIf
	If q.IsRunning() && q.GetStageDone(230) && !q.GetStageDone(240)
		ok = False
	EndIf
	Return ok
EndFunction

Bool Function FixGlobal(Bool abNotify)
{Unlocks Dragonrend when the global is stuck at 1. Returns True if it did.}
	GlobalVariable g = Game.GetForm(0xCAF93) as GlobalVariable
	If g.GetValue() != 0.0 && SafeToResetGlobal()
		g.SetValue(0.0)
		If abNotify
			Debug.Notification("Alduin's Bane Fix: Dragonrend unlocked")
		EndIf
		Return True
	EndIf
	Return False
EndFunction

Bool Function KillDragon1(Quest q)
{Kills the first dragon. Returns True if it was alive.}
	Actor d = (q.GetAlias(55) as ReferenceAlias).GetActorRef()
	If d && !d.IsDead() && q.GetStageDone(32)
		d.Kill(None)
		Debug.Notification("Alduin's Bane Fix: first dragon unstuck")
		Return True
	EndIf
	Return False
EndFunction

Function LandAncientAlduin(Quest q)
{Moves the past Alduin to his landing marker.}
	Actor a = (q.GetAlias(57) as ReferenceAlias).GetActorRef()
	If a && q.GetStageDone(52)
		a.Enable(False)
		a.MoveTo(Game.GetForm(0xCDA03) as ObjectReference, 0.0, 0.0, 0.0, True)
		Debug.Notification("Alduin's Bane Fix: Alduin moved to his landing spot")
	EndIf
EndFunction

Function DisableAncientAlduin(Quest q)
{Removes the past Alduin.}
	Actor a = (q.GetAlias(57) as ReferenceAlias).GetActorRef()
	If a && !a.IsDisabled()
		a.Disable(False)
	EndIf
EndFunction

Function FixFriendlyFactions(Actor akAlduin, Actor akPlayer)
{Makes the player's factions that are friends or allies of Alduin's faction its enemies.
 The quest only does it for PlayerFaction (stage 100). White Hearth's is handled by FormID,
 because Faction.GetReaction does not report it. Reactions: 2 ally, 3 friend.}
	Faction alduinFac = Game.GetForm(0x44243) as Faction
	If !alduinFac
		Return
	EndIf
	Faction[] facs = akPlayer.GetFactions(-128, 127)
	Debug.Trace("ABF: reaction Alduin->player " + akAlduin.GetFactionReaction(akPlayer) + ", relationship " + akAlduin.GetRelationshipRank(akPlayer) + ", Alduin in faction 44243: " + akAlduin.IsInFaction(alduinFac) + ", player factions: " + facs.Length)
	Int i = facs.Length
	While i > 0
		i -= 1
		If facs[i] && (facs[i].GetReaction(alduinFac) >= 2 || alduinFac.GetReaction(facs[i]) >= 2)
			MakeEnemy(facs[i], alduinFac)
		EndIf
	EndWhile
	Faction whiteHearth = Game.GetFormFromFile(0x403D0E, "White Hearth.esp") as Faction
	If whiteHearth
		Debug.Trace("ABF: player in White Hearth's faction: " + akPlayer.IsInFaction(whiteHearth))
		MakeEnemy(whiteHearth, alduinFac)
	EndIf
EndFunction

Function MakeEnemy(Faction akFaction, Faction akAlduinFac)
{Makes both factions enemies and logs the reaction before and after.}
	Int before = akFaction.GetReaction(akAlduinFac)
	akFaction.SetEnemy(akAlduinFac, False, False)
	Debug.Trace("ABF: " + akFaction + " with Alduin: reaction " + before + " -> " + akFaction.GetReaction(akAlduinFac))
EndFunction

Bool Function MakeHostile(Quest q)
{If Alduin is not hostile, fixes the factions and, once the fight is on (stage 120), restarts combat.
 During the talk before the fight, fixing the factions once is enough. After 5 tries in a row it tries every 30 s. Returns True if he became hostile.}
	Actor al = (q.GetAlias(61) as ReferenceAlias).GetActorRef()
	Actor player = Game.GetPlayer()
	If !al || al.IsDead() || al.IsHostileToActor(player)
		tickG = 0
		Return False
	EndIf
	If !q.GetStageDone(120)
		If tickG == 0
			FixFriendlyFactions(al, player)
			tickG = 1
		EndIf
		Return False
	EndIf
	tickG += 1
	If tickG > 5 && tickG % 10 != 0
		Return False
	EndIf
	FixFriendlyFactions(al, player)
	al.StartCombat(player)
	Utility.Wait(0.5)
	Bool hostile = al.IsHostileToActor(player)
	Debug.Trace("ABF: try " + tickG + ", stage " + q.GetStage() + ", hostile: " + hostile)
	Return hostile
EndFunction

String Function HostilityStatus(Quest q)
{Alduin's state for the panel: "hostile;target". Hostile: -1 no data, 0 no, 1 yes. Target: 0 none, 1 player, 2 other.}
	If !q.GetStageDone(100) || q.GetStageDone(200)
		Return "-1;0"
	EndIf
	Actor al = (q.GetAlias(61) as ReferenceAlias).GetActorRef()
	If !al
		Return "-1;0"
	EndIf
	Actor target = al.GetCombatTarget()
	String who = "0"
	If target == Game.GetPlayer()
		who = "1"
	ElseIf target
		who = "2"
	EndIf
	If al.IsHostileToActor(Game.GetPlayer())
		Return "1;" + who
	EndIf
	Return "0;" + who
EndFunction

Function ReviveFight(Quest q, Bool abReset)
{Restarts the fight; abReset also disables and enables Alduin.}
	Actor al = (q.GetAlias(61) as ReferenceAlias).GetActorRef()
	If !al
		Return
	EndIf
	FixFriendlyFactions(al, Game.GetPlayer())
	If abReset
		al.Disable(False)
		Utility.Wait(0.5)
		al.Enable(False)
	EndIf
	If q.GetStageDone(100) && !q.GetStageDone(120)
		q.SetStage(120)
	ElseIf q.GetStageDone(120) && !q.GetStageDone(200)
		al.SetActorValue("Aggression", 1.0)
		al.StartCombat(Game.GetPlayer())
	EndIf
EndFunction

Function ReleaseAlduin(Quest q)
{Releases the beaten Alduin in the original scene's order (end of his line, phase 13): 230 calms him and
 lets him leave, 220 completes the quest.}
	Debug.Trace("ABF: releasing Alduin at stage " + q.GetStage() + ", waited " + tickE + " ticks")
	q.SetStage(230)
	q.SetStage(220)
EndFunction

Function ProtectEscape(Quest q)
{Makes Alduin untouchable (ghost) while he leaves, so followers' hits do not keep him on the ground.
 The game does the same with Harkon. Stage 240 deletes this Alduin, so there is nothing to undo.}
	Actor al = (q.GetAlias(61) as ReferenceAlias).GetActorRef()
	If al
		al.SetGhost(True)
		Debug.Trace("ABF: Alduin released and untouchable, flying: " + al.IsFlying() + ", bleeding out: " + al.IsBleedingOut())
	EndIf
EndFunction

Function ConcludeEscape(Quest q)
{Does what his escape package does when it ends (240). Completes the quest first, because 240 stops it.}
	If !q.GetStageDone(220)
		q.SetStage(220)
	EndIf
	q.SetStage(240)
EndFunction

Function Watchdog(Quest q)
{One pass of every automatic fix. Runs every 3 s while the quest does.}
	WatchFirstDragon(q)
	WatchLanding(q)
	WatchFight(q)
	WatchEnding(q)
	WatchEscape(q)
EndFunction

Function WatchFirstDragon(Quest q)
{First dragon alive after stage 32 without reaching 42: kills it 45 s after 35, or 150 s after 32.}
	Actor d = (q.GetAlias(55) as ReferenceAlias).GetActorRef()
	If d && !d.IsDead() && q.GetStageDone(32) && !q.GetStageDone(42)
		tickA += 1
		Int limit = 50
		If q.GetStageDone(35)
			limit = 15
		EndIf
		If tickA >= limit
			KillDragon1(q)
			tickA = 0
		EndIf
	Else
		tickA = 0
	EndIf
EndFunction

Function WatchLanding(Quest q)
{Past Alduin does not land (52 without 60 for 90 s): moves him to the landing marker (UESP's fix).}
	If q.GetStageDone(52) && !q.GetStageDone(60)
		tickB += 1
		If tickB >= 30
			LandAncientAlduin(q)
			tickB = 0
		EndIf
	Else
		tickB = 0
	EndIf
EndFunction

Function WatchFight(Quest q)
{Present-day fight: removes the past Alduin, who must not exist after stage 100, and keeps the present one hostile
 (another mod's faction can make him friendly, e.g. White Hearth) and aggressive.}
	If !q.GetStageDone(100)
		Return
	EndIf
	DisableAncientAlduin(q)
	If q.GetStageDone(200)
		Return
	EndIf
	If MakeHostile(q)
		Debug.Notification("Alduin's Bane Fix: Alduin is now hostile to you")
	EndIf
	If q.GetStageDone(120)
		Actor al = (q.GetAlias(61) as ReferenceAlias).GetActorRef()
		If al && !al.IsDead() && al.GetActorValue("Aggression") < 1.0
			ReviveFight(q, False)
			Debug.Notification("Alduin's Bane Fix: Alduin is fighting again")
		EndIf
	EndIf
EndFunction

Function WatchEnding(Quest q)
{Alduin beaten and his last line never ends (200 without 230 for 30 s): releases him.
 The whole line takes about 27 s, so a shorter wait could cut it when nothing is wrong.}
	If q.GetStageDone(200) && !q.GetStageDone(230)
		tickE += 1
		If tickE >= 10
			ReleaseAlduin(q)
			Debug.Notification("Alduin's Bane Fix: Alduin released")
			tickE = 0
		EndIf
	Else
		tickE = 0
	EndIf
EndFunction

Function WatchEscape(Quest q)
{Alduin released (230): nobody can hold him down. If he has not left after 120 s (no 240), ends the escape.}
	If q.GetStageDone(230) && !q.GetStageDone(240)
		tickF += 1
		If tickF == 1
			ProtectEscape(q)
		ElseIf tickF >= 40
			ConcludeEscape(q)
			Debug.Notification("Alduin's Bane Fix: Alduin's escape finished")
			tickF = 0
		EndIf
	Else
		tickF = 0
	EndIf
EndFunction

Function ExecCommand(Quest q, Int c)
{Runs a panel command: 1 to 4 vision, 11, 12 and 14 fight, 13 Dragonrend.}
	Bool vis = q.IsRunning() && q.GetStageDone(20) && !q.GetStageDone(100)
	Bool fig = q.IsRunning() && q.GetStageDone(100) && !q.GetStageDone(240)
	If c == 1 && vis
		If !KillDragon1(q)
			Debug.Notification("Alduin's Bane Fix: first dragon already dead or not there yet")
		EndIf
	ElseIf c == 2 && vis
		LandAncientAlduin(q)
	ElseIf c == 3 && vis
		If !q.GetStageDone(70)
			q.SetStage(70)
		EndIf
		Debug.Notification("Alduin's Bane Fix: Dragonrend learned")
	ElseIf c == 4 && vis
		If !q.GetStageDone(70)
			q.SetStage(70)
		EndIf
		q.SetStage(100)
		DisableAncientAlduin(q)
		Debug.Notification("Alduin's Bane Fix: vision ended")
	ElseIf c == 11 && fig
		FixGlobal(False)
		ReviveFight(q, False)
		Debug.Notification("Alduin's Bane Fix: fight restarted")
	ElseIf c == 12 && fig
		FixGlobal(False)
		ReviveFight(q, True)
		Debug.Notification("Alduin's Bane Fix: Alduin reset")
	ElseIf c == 13
		If !FixGlobal(True)
			Debug.Notification("Alduin's Bane Fix: Dragonrend works, or the quest blocks it on purpose")
		EndIf
	ElseIf c == 14 && fig
		If !q.GetStageDone(200)
			Debug.Notification("Alduin's Bane Fix: only works after Alduin is beaten")
		ElseIf !q.GetStageDone(230)
			ReleaseAlduin(q)
			Debug.Notification("Alduin's Bane Fix: Alduin released")
		Else
			ConcludeEscape(q)
			Debug.Notification("Alduin's Bane Fix: Alduin's escape finished")
		EndIf
	Else
		Debug.Notification("Alduin's Bane Fix: not available at this point of the quest")
	EndIf
EndFunction

Function ReadCommand(Quest q)
{Takes the pending panel command, if any.}
	String CMD = "Data/SKSE/Plugins/ABF_cmd.txt"
	If MiscUtil.FileExists(CMD)
		Int code = MiscUtil.ReadFromFile(CMD) as Int
		If code != 0
			MiscUtil.WriteToFile(CMD, "0", False, False)
			ExecCommand(q, code)
		EndIf
	EndIf
EndFunction

Function WriteStatus(Quest q)
{Writes the state the panel shows.}
	Int phase = 0
	If q.IsRunning() && q.GetStageDone(20) && !q.GetStageDone(100)
		phase = 1
	EndIf
	If q.IsRunning() && q.GetStageDone(100) && !q.GetStageDone(240)
		phase = 2
	EndIf
	Int g = (Game.GetForm(0xCAF93) as GlobalVariable).GetValue() as Int
	String txt = phase + ";" + q.GetStage() + ";" + g + ";" + HostilityStatus(q)
	MiscUtil.WriteToFile("Data/SKSE/Plugins/ABF_status.txt", txt, False, False)
EndFunction

Event OnUpdate()
	Float wait = 5.0
	Quest q = Game.GetForm(0x36193) as Quest
	If q.IsRunning() && q.GetStageDone(20) && !q.GetStageDone(240)
		wait = 3.0
		Watchdog(q)
	EndIf
	FixGlobal(True)
	ReadCommand(q)
	WriteStatus(q)
	RegisterForSingleUpdate(wait)
EndEvent
