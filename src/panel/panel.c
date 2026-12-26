/*
 * AlduinsBaneFix (SKSE64): the mod's SKSE Menu Framework panel. It never touches the game's
 * memory: it draws the panel and talks to the Papyrus script through two text files, which the
 * script reads and writes with PapyrusUtil:
 *   Data/SKSE/Plugins/ABF_status.txt  (Papyrus -> panel) "phase;stage;global;hostile;target"
 *   Data/SKSE/Plugins/ABF_cmd.txt     (panel -> Papyrus) command number
 */
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>

static char STATUS_FILE[MAX_PATH * 2];
static char CMD_FILE[MAX_PATH * 2];

static void init_paths(void)
{
    char exe[MAX_PATH]; DWORD n = GetModuleFileNameA(NULL, exe, MAX_PATH);
    char* slash = (n > 0) ? strrchr(exe, '\\') : NULL;
    if (slash) *slash = 0; else strcpy(exe, ".");
    snprintf(STATUS_FILE, sizeof STATUS_FILE, "%s\\Data\\SKSE\\Plugins\\ABF_status.txt", exe);
    snprintf(CMD_FILE, sizeof CMD_FILE, "%s\\Data\\SKSE\\Plugins\\ABF_cmd.txt", exe);
}

typedef struct {
    uint32_t dataVersion;
    uint32_t pluginVersion;
    char     name[256];
    char     author[256];
    char     supportEmail[252];
    uint32_t versionIndependenceEx;
    uint32_t versionIndependence;
    uint32_t compatibleVersions[16];
    uint32_t seVersionRequired;
} SKSEPluginVersionData;

__declspec(dllexport) SKSEPluginVersionData SKSEPlugin_Version = {
    1, PLUGIN_VERSION, "AlduinsBaneFix", "Mognatti", "",
    1,   /* NoStructUse */
    1,   /* AddressLibraryPostAE: uses no game address */
    { 0 }, 0
};

typedef struct {
    uint32_t skseVersion, runtimeVersion, editorVersion, isEditor;
    void*    (*QueryInterface)(uint32_t id);
    uint32_t (*GetPluginHandle)(void);
    uint32_t (*GetReleaseIndex)(void);
    const void* (*GetPluginInfo)(const char* name);
} SKSEInterface;

typedef struct { const char* sender; uint32_t type; uint32_t dataLen; void* data; } SKSEMessage;
typedef void (*SKSEMessageHandler)(SKSEMessage*);
typedef struct {
    uint32_t interfaceVersion;
    bool (*RegisterListener)(uint32_t listener, const char* sender, SKSEMessageHandler handler);
    bool (*Dispatch)(uint32_t sender, uint32_t type, void* data, uint32_t dataLen, const char* receiver);
    void* (*GetEventDispatcher)(uint32_t dispatcherId);
} SKSEMessagingInterface;

typedef struct { float x, y; } ImVec2;
typedef void (__stdcall *RenderFn)(void);
typedef void (*AddSectionItemFn)(const char*, RenderFn);
typedef void (*TextUnformattedFn)(const char*, const char*);
typedef void (*TextWrappedFn)(const char*, ...);
typedef void (*SeparatorTextFn)(const char*);
typedef bool (*ButtonFn)(const char*, ImVec2);
typedef void (*VoidFn)(void);
typedef void (*BeginDisabledFn)(bool);

static TextUnformattedFn pText;
static TextWrappedFn     pWrapped;
static SeparatorTextFn   pSepText;
static ButtonFn          pButton;
static VoidFn            pSpacing, pEndDisabled;
static BeginDisabledFn   pBeginDisabled;

static uint32_t g_handle;
static char g_sent[160];

static void read_status(int* phase, int* stage, int* glob, int* hostile, int* target)
{
    *phase = -1; *stage = 0; *glob = 0; *hostile = -1; *target = 0;
    FILE* f = fopen(STATUS_FILE, "r");
    if (!f) return;
    char buf[128] = {0};
    if (fgets(buf, sizeof buf, f)) sscanf(buf, "%d;%d;%d;%d;%d", phase, stage, glob, hostile, target);
    fclose(f);
}

static void send_cmd(int cmd, const char* what)
{
    FILE* f = fopen(CMD_FILE, "w");
    if (f) {
        fprintf(f, "%d", cmd);
        fclose(f);
        snprintf(g_sent, sizeof g_sent, "Sent: %s. Close the menu to run it.", what);
    } else {
        snprintf(g_sent, sizeof g_sent, "Error: could not write the command file");
    }
}

static void button(const char* label, int cmd, bool enabled)
{
    ImVec2 sz = { 0.0f, 0.0f };
    pBeginDisabled(!enabled);
    if (pButton(label, sz)) send_cmd(cmd, label);
    pEndDisabled();
}

static void __stdcall render(void)
{
    int phase, stage, glob, hostile, target;
    read_status(&phase, &stage, &glob, &hostile, &target);
    char line[200];

    pSepText("Quest state");
    if (phase < 0) {
        pWrapped("%s", "No data yet. Load a save and wait a few seconds.");
    } else {
        const char* name = phase == 1 ? "Elder Scroll vision" : phase == 2 ? "Fight with Alduin" : "Outside the quest";
        snprintf(line, sizeof line, "Part: %s (stage %d)", name, stage);
        pText(line, NULL);
        pText(glob ? "Dragonrend: BLOCKED (global stuck at 1)" : "Dragonrend: working", NULL);
        if (hostile >= 0) {
            snprintf(line, sizeof line, "Alduin hostile to you: %s | current target: %s", hostile ? "yes" : "no",
                     target == 1 ? "you" : target == 2 ? "someone else (e.g. Paarthurnax)" : "none");
            pText(line, NULL);
        }
    }
    pSpacing();
    pWrapped("%s", "The fixes run on their own. Use the buttons only if you are stuck, and save first. A command runs when you close the menu.");

    pSepText("Elder Scroll vision");
    button("Kill the first dragon", 1, phase == 1);
    button("Make Alduin land", 2, phase == 1);
    button("Learn Dragonrend (skips the scene)", 3, phase == 1);
    button("End the vision", 4, phase == 1);

    pSepText("Fight with Alduin");
    button("Restart the fight", 11, phase == 2);
    button("Reset Alduin (disable/enable)", 12, phase == 2);
    button("Finish Alduin's escape", 14, phase == 2);

    pSepText("General");
    button("Unlock Dragonrend", 13, phase >= 0 && glob);

    if (g_sent[0]) { pSpacing(); pText(g_sent, NULL); }
}

static void on_message(SKSEMessage* msg)
{
    if (!msg || msg->type != 1 /* kPostPostLoad */) return;
    HMODULE smf = GetModuleHandleA("SKSEMenuFramework");
    if (!smf) return;
    AddSectionItemFn add = (AddSectionItemFn)GetProcAddress(smf, "AddSectionItem");
    pText          = (TextUnformattedFn)GetProcAddress(smf, "igTextUnformatted");
    pWrapped       = (TextWrappedFn)GetProcAddress(smf, "igTextWrapped");
    pSepText       = (SeparatorTextFn)GetProcAddress(smf, "igSeparatorText");
    pButton        = (ButtonFn)GetProcAddress(smf, "igButton");
    pSpacing       = (VoidFn)GetProcAddress(smf, "igSpacing");
    pBeginDisabled = (BeginDisabledFn)GetProcAddress(smf, "igBeginDisabled");
    pEndDisabled   = (VoidFn)GetProcAddress(smf, "igEndDisabled");
    if (!add || !pText || !pWrapped || !pSepText || !pButton || !pSpacing || !pBeginDisabled || !pEndDisabled) return;
    add("Alduin's Bane Fix/Unstick", render);
}

__declspec(dllexport) bool SKSEPlugin_Load(const SKSEInterface* skse)
{
    init_paths();
    g_handle = skse->GetPluginHandle();
    SKSEMessagingInterface* m = (SKSEMessagingInterface*)skse->QueryInterface(5 /* kInterface_Messaging */);
    if (m) m->RegisterListener(g_handle, "SKSE", on_message);
    return true;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { (void)h; (void)r; (void)p; return TRUE; }
