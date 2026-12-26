/*
 * ABF_FightWithMeGuard (SKSE64): stops a Fight With Me CTD on scene changes.
 *
 * When you read the Elder Scroll (MQ206), Fight With Me tells a follower to equip a weapon while
 * the follower has no AI process, and the game crashes in ActorEquipManager::EquipObject
 * (SkyrimSE.exe+70DB20).
 *
 * This plugin sits in front of EquipObject and skips the order only when both are true:
 *   1. the actor has no active AI process;
 *   2. the order came from FightWithMe.dll or FightWithMePaths.dll.
 * Every other call goes through unchanged. Fight With Me decides again later.
 *
 * Works only on Skyrim 1.6.1170, and only on top of a detour another mod already put on the
 * function (SeverActionsNative.dll). Otherwise it changes nothing and says so in the log.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

/* ------------------------------------------------------------------ SKSE */

enum { RUNTIME_1_6_1170 = 0x01064920 };

typedef struct {
    uint32_t dataVersion, pluginVersion;
    char     name[256], author[256], supportEmail[252];
    uint32_t versionIndependenceEx, versionIndependence;
    uint32_t compatibleVersions[16];
    uint32_t seVersionRequired;
} SKSEPluginVersionData;

__declspec(dllexport) SKSEPluginVersionData SKSEPlugin_Version = {
    1, PLUGIN_VERSION, "ABF_FightWithMeGuard", "Mognatti", "", 0, 0, { RUNTIME_1_6_1170, 0 }, 0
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
} SKSEMessagingInterface;

enum { MSG_PRE_LOAD_GAME = 2, MSG_POST_LOAD_GAME = 3, MSG_NEW_GAME = 7, MSG_DATA_LOADED = 8 };

/* ------------------------------------------------- target: Skyrim 1.6.1170 */

enum {
    RVA_EQUIP_OBJECT = 0x6C9820,   /* ActorEquipManager::EquipObject, ID 38894 */
    FORM_ID = 0x14,                /* TESForm::formID */
    ACTOR_PROCESS = 0xF8,          /* Actor::currentProcess (1.6.629 and later) */
    STACK_SCAN = 128               /* stack values checked to find the caller */
};

typedef struct { void *middleLow, *middleHigh, *high; } AIProcess;
typedef struct { uintptr_t base, size; } Range;

static Range g_fwm[2];
static volatile LONG g_installed, g_calls, g_ready, g_blocked, g_odd;
void* g_next __attribute__((used));   /* detour that was already there */

/* ------------------------------------------------------------------- log */

static HANDLE g_log = INVALID_HANDLE_VALUE;

static void log_line(const char* fmt, ...)
{
    char msg[512], line[600]; va_list ap; SYSTEMTIME t; DWORD w;
    va_start(ap, fmt); vsnprintf(msg, sizeof msg, fmt, ap); va_end(ap);
    GetLocalTime(&t);
    int n = snprintf(line, sizeof line, "[%04d-%02d-%02d %02d:%02d:%02d.%03d] %s\r\n",
                     t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, msg);
    if (g_log != INVALID_HANDLE_VALUE) WriteFile(g_log, line, n, &w, NULL);
}

static void log_open(void)
{
    char path[MAX_PATH * 2], docs[MAX_PATH] = "";
    if (SHGetFolderPathA(NULL, CSIDL_PERSONAL, NULL, 0, docs) != S_OK) return;
    snprintf(path, sizeof path, "%s\\My Games\\Skyrim Special Edition\\SKSE\\ABF_FightWithMeGuard.log", docs);
    g_log = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
}

/* ----------------------------------------------------------------- guard */

static Range module_range(const char* name)
{
    Range r = { 0, 0 };
    uint8_t* m = (uint8_t*)GetModuleHandleA(name);
    if (m) {
        r.base = (uintptr_t)m;
        r.size = ((IMAGE_NT_HEADERS64*)(m + ((IMAGE_DOS_HEADER*)m)->e_lfanew))->OptionalHeader.SizeOfImage;
    }
    return r;
}

/* End of the current stack, read from the TEB. */
static inline const uintptr_t* stack_base(void)
{
    const uintptr_t* v;
    __asm__ volatile("movq %%gs:0x08, %0" : "=r"(v));
    return v;
}

/* Is there a Fight With Me address near the top of the stack? Works with other detours in between. */
static bool asked_by_fwm(const uintptr_t* sp)
{
    const uintptr_t* end = stack_base();
    for (int i = 0; i < STACK_SCAN && sp + i < end; ++i)
        for (int k = 0; k < 2; ++k)
            if (sp[i] - g_fwm[k].base < g_fwm[k].size) return true;
    return false;
}

/* Whether to skip the equip order. Called by the entry below. */
__attribute__((used)) bool guard_should_skip(const uint8_t* actor, const uint8_t* object, const uintptr_t* sp)
{
    InterlockedIncrement(&g_calls);
    if (!actor) return false;
    const void* p = *(const void* const*)(actor + ACTOR_PROCESS);
    AIProcess ai = { NULL, NULL, NULL };
    if (p && !ReadProcessMemory(GetCurrentProcess(), p, &ai, sizeof ai, NULL)) {
        if (!InterlockedExchange(&g_odd, 1)) log_line("WARNING: unreadable AI process (%p), order let through", p);
        return false;
    }
    if (ai.middleHigh && ai.high) { InterlockedIncrement(&g_ready); return false; }
    if (!asked_by_fwm(sp)) return false;
    LONG n = InterlockedIncrement(&g_blocked);
    if (n <= 50)
        log_line("skipped Fight With Me order #%ld: actor %08X, item %08X, AI process %s", n,
                 *(const uint32_t*)(actor + FORM_ID), object ? *(const uint32_t*)(object + FORM_ID) : 0,
                 !p ? "missing" : "inactive");
    return true;
}

/* Keeps the arguments and goes on to the previous detour, or returns without equipping. */
__asm__(
    ".text\n.p2align 4\n.globl guard_entry\n.def guard_entry; .scl 2; .type 32; .endef\n"
    ".seh_proc guard_entry\nguard_entry:\n"
    "subq $0x48, %rsp\n.seh_stackalloc 0x48\n.seh_endprologue\n"
    "movq %rcx, 0x20(%rsp)\nmovq %rdx, 0x28(%rsp)\nmovq %r8, 0x30(%rsp)\nmovq %r9, 0x38(%rsp)\n"
    "movq %rdx, %rcx\nmovq %r8, %rdx\nleaq 0x48(%rsp), %r8\n"
    "call guard_should_skip\n"
    "movq 0x20(%rsp), %rcx\nmovq 0x28(%rsp), %rdx\nmovq 0x30(%rsp), %r8\nmovq 0x38(%rsp), %r9\n"
    "testb %al, %al\n"
    "leaq 0x48(%rsp), %rsp\n"
    "jne 1f\n"
    "jmpq *g_next(%rip)\n"
    "1: ret\n.seh_endproc\n");
extern void guard_entry(void);

/* ------------------------------------------------------------- install */

/* Executable memory within 2 GB of the function, to fit the 5-byte jump. */
static uint8_t* alloc_near(uintptr_t target)
{
    for (uintptr_t d = 0x10000; d < 0x7FF00000; d += 0x10000) {
        if (target <= d) break;
        void* p = VirtualAlloc((void*)((target - d) & ~(uintptr_t)0xFFFF), 0x1000, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (p) return p;
    }
    return NULL;
}

/* Changes only the target of the existing jump, with one atomic 8-byte write. */
static bool install(uint8_t* fn)
{
    static const uint8_t jmp[6] = { 0xFF, 0x25, 0, 0, 0, 0 };
    union { uint64_t q; uint8_t b[8]; } was, now;
    void (*entry)(void) = guard_entry;
    DWORD old, tmp; int32_t rel;

    memcpy(&was, fn, 8);
    if (was.b[0] != 0xE9) { log_line("no other mod's detour on the function yet (byte %02X)", was.b[0]); return false; }
    memcpy(&rel, was.b + 1, 4);
    g_next = fn + 5 + rel;

    uint8_t* stub = alloc_near((uintptr_t)fn);
    if (!stub) { log_line("no memory near the game"); return false; }
    memcpy(stub, jmp, 6);
    memcpy(stub + 6, &entry, 8);
    if (!VirtualProtect(stub, 0x1000, PAGE_EXECUTE_READ, &tmp)) return false;

    rel = (int32_t)(stub - (fn + 5));
    now = was;
    memcpy(now.b + 1, &rel, 4);
    if (!VirtualProtect(fn, 8, PAGE_EXECUTE_READWRITE, &old)) return false;
    bool ok = InterlockedCompareExchange64((volatile LONG64*)fn, now.q, was.q) == (LONG64)was.q;
    VirtualProtect(fn, 8, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), fn, 8);
    return ok;
}

/* Tries to install after the other mods placed their detours; repeats until it can. */
static void try_install(void)
{
    if (g_installed) return;
    g_fwm[0] = module_range("FightWithMe.dll");
    g_fwm[1] = module_range("FightWithMePaths.dll");
    if (!g_fwm[0].base) { log_line("guard OFF: Fight With Me is not loaded"); return; }
    if (install((uint8_t*)GetModuleHandleA(NULL) + RVA_EQUIP_OBJECT)) {
        g_installed = 1;
        log_line("guard ON");
    } else {
        log_line("guard OFF for now, will try again when a save loads");
    }
}

static void on_message(SKSEMessage* msg)
{
    if (!msg) return;
    if (msg->type == MSG_DATA_LOADED || msg->type == MSG_PRE_LOAD_GAME || msg->type == MSG_NEW_GAME) try_install();
    if (msg->type == MSG_POST_LOAD_GAME)
        log_line("save loaded: %ld equip orders seen, %ld with a ready actor, %ld skipped", g_calls, g_ready, g_blocked);
}

__declspec(dllexport) bool SKSEPlugin_Load(const SKSEInterface* skse)
{
    log_open();
    log_line("==== ABF_FightWithMeGuard " VERSION " ====");
    if (skse->runtimeVersion != RUNTIME_1_6_1170) { log_line("guard OFF: only knows Skyrim 1.6.1170"); return true; }
    SKSEMessagingInterface* m = (SKSEMessagingInterface*)skse->QueryInterface(5);
    if (!m || !m->RegisterListener(skse->GetPluginHandle(), "SKSE", on_message)) log_line("guard OFF: no SKSE messages");
    return true;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { (void)p; if (r == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(h); return TRUE; }
