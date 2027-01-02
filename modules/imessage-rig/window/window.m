/*
 * Regatta Messages.app: the one program on a Mac that is given Full Disk Access to read Messages for the Antigravity kit.
 *
 * macOS charges a read to the app a process was started by, and gives access by app. So this one does one thing: it starts
 * Apple's Python on the program that is sealed in its own body (the section __TEXT,__program: window.py with the reader and
 * the core it needs), asks the person in a window of its own before anything is opened, and shows the answer there. Whoever
 * starts it, an agent in Antigravity too, gets no word of it back: not on a stream, not in the exit code.
 *
 * What pins it. bin/agy-kit builds it on this Mac from a verified release and signs it ad hoc with the hardened runtime. macOS
 * keys an ad hoc signature's access on the exact code, program included: an edited app is another app, without access, and a new
 * build must be allowed again. Python is Apple's own, from the command line tools, by a path that only root can write,
 * started isolated and without site packages (-I -S -B), with an environment made here and no other open file. Apple's build
 * looks for bytecode in the person's own Library, where any program writes: pycache_prefix sends it to an empty folder of root's.
 *
 *   open -n "Regatta Messages.app" --args read --chat self --last 5      as the kit's launcher does
 *   Contents/MacOS/regatta-messages --self-test                       exit 0 when the sealed program loads; no window, no store
 *
 * It SPAWNS Python and never becomes it: the child is then judged by this app's access (wharf-runs' claude-host.c has the probes).
 */
#import <Cocoa/Cocoa.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <float.h>
#include <libproc.h>
#include <limits.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef PYTHON
#error "bin/agy-kit names Apple's Python: -DPYTHON='\"/absolute/path\"'"
#endif

/* Every folder down to PATH, and PATH, belongs to root and takes nobody else's writes. */
static BOOL roots_alone(const char *path) {
    char part[PATH_MAX];
    struct stat st;
    if (strlcpy(part, path, sizeof part) >= sizeof part || part[0] != '/') return NO;
    for (char *end = part + strlen(part); end > part;) {
        if (lstat(part, &st) != 0 || st.st_uid != 0) return NO;
        if (!S_ISLNK(st.st_mode) && (st.st_mode & (S_IWGRP | S_IWOTH))) return NO;
        end = strrchr(part, '/');
        *end = 0;
    }
    return lstat("/", &st) == 0 && st.st_uid == 0 && !(st.st_mode & (S_IWGRP | S_IWOTH));
}

static BOOL python_is_apples(void) {
    char where[PATH_MAX];
    return roots_alone(PYTHON) && realpath(PYTHON, where) && roots_alone(where);
}

/* The process whose access counts for this one: `itself`, a path, or nothing where macOS no longer says. */
static NSString *judged_by(void) {
    pid_t (*responsible)(pid_t) = (pid_t (*)(pid_t))dlsym(RTLD_DEFAULT, "responsibility_get_pid_responsible_for_pid");
    pid_t pid = responsible ? responsible(getpid()) : 0;
    char path[PROC_PIDPATHINFO_MAXSIZE];
    if (pid == getpid()) return @"itself";
    return pid > 0 && proc_pidpath(pid, path, sizeof path) > 0 ? @(path) : nil;
}

/* --- the window ---------------------------------------------------------------------------------------------------- */

static void start_app(void) {
    /* the words after --args are for the program, not documents to open */
    [[NSUserDefaults standardUserDefaults] registerDefaults:@{@"NSTreatUnknownArgumentsAsOpen": @"NO"}];
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    NSMenu *bar = [NSMenu new], *edit = [[NSMenu alloc] initWithTitle:@"Edit"];   /* Command-C works through a menu alone */
    [bar addItem:[NSMenuItem new]];
    NSMenuItem *item = [NSMenuItem new];
    [bar addItem:item];
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    [item setSubmenu:edit];
    [NSApp setMainMenu:bar];
    [NSApp finishLaunching];
}

static NSInteger run(NSAlert *alert) {
    alert.window.sharingType = NSWindowSharingNone;   /* older systems alone heed it: the README says who must not see the screen */
    [NSApp activateIgnoringOtherApps:YES];
    NSInteger pressed = [alert runModal];
    [alert.window orderOut:nil];
    return pressed;
}

static NSString *text_in(NSDictionary *frame, NSString *key) {
    id value = frame[key];
    return [value isKindOfClass:[NSString class]] ? value : @"";
}

static BOOL ask(NSDictionary *frame) {
    NSAlert *alert = [NSAlert new];
    alert.messageText = text_in(frame, @"ask");
    alert.informativeText = text_in(frame, @"text");
    [alert addButtonWithTitle:@"Cancel"];   /* first, so Return means no */
    [alert addButtonWithTitle:text_in(frame, @"yes")];
    return run(alert) == NSAlertSecondButtonReturn;
}

static void show(NSString *title, NSString *text) {
    NSRect size = NSMakeRect(0, 0, 680, 420);
    NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:size];
    NSTextView *view = [[NSTextView alloc] initWithFrame:size];
    view.editable = NO;
    view.selectable = YES;   /* the person copies what they choose to */
    view.font = [NSFont userFixedPitchFontOfSize:12];
    view.string = text;
    view.verticallyResizable = YES;
    view.maxSize = NSMakeSize(FLT_MAX, FLT_MAX);
    view.autoresizingMask = NSViewWidthSizable;
    scroll.hasVerticalScroller = YES;
    scroll.documentView = view;
    NSAlert *alert = [NSAlert new];
    alert.messageText = title;
    alert.accessoryView = scroll;
    [alert addButtonWithTitle:@"Close"];
    run(alert);
}

/* --- the program --------------------------------------------------------------------------------------------------- */

static BOOL write_all(int fd, const void *data, size_t n) {
    for (const char *at = data; n > 0;) {
        ssize_t w = write(fd, at, n);
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return NO;
        at += w;
        n -= (size_t)w;
    }
    return YES;
}

/* Runs the sealed program on ARGV. Nil when it had its last word, else why it had none. TESTING asks and shows nothing. */
static NSString *session(int argc, const char **argv, BOOL testing) {
    unsigned long size = 0;
    const uint8_t *program = getsectiondata(&_mh_execute_header, "__TEXT", "__program", &size);
    if (!program || !size) return @"This app holds no program: run agy-kit messages on.";
    if (!python_is_apples())
        return @"Apple's Python is not there, or another user can change it: run xcode-select --install, then agy-kit.";

    int in[2], out[2], code[2];
    if (pipe(in) || pipe(out) || pipe(code)) return @"No pipe could be made.";
    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_adddup2(&files, in[0], 0);
    posix_spawn_file_actions_adddup2(&files, out[1], 1);
    posix_spawn_file_actions_addopen(&files, 2, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_adddup2(&files, code[0], 3);   /* last: 3 may be one of the pipes until here */
    posix_spawnattr_t how;
    posix_spawnattr_init(&how);
    posix_spawnattr_setflags(&how, POSIX_SPAWN_CLOEXEC_DEFAULT);   /* the child gets 0 to 3 and no other */

    NSString *judge = judged_by();
    char *env[] = {"PATH=/usr/bin:/bin", "LANG=en_US.UTF-8",
                   judge ? strdup([@"READER_IS=" stringByAppendingString:judge].UTF8String) : NULL, NULL};
    const char *fixed[] = {PYTHON, "-I", "-S", "-B", "-X", "pycache_prefix=/var/empty", "-c",
        "import os\nexec(compile(os.fdopen(3, encoding='utf-8').read(), 'window.py', 'exec'))"};
    enum { FIXED = sizeof fixed / sizeof *fixed };
    const char **args = calloc((size_t)argc + FIXED + 1, sizeof *args);
    if (!args) return @"No memory.";
    memcpy(args, fixed, sizeof fixed);
    for (int i = 1; i < argc; i++) args[FIXED + i - 1] = argv[i];

    pid_t child = 0;
    int rc = posix_spawn(&child, PYTHON, &files, &how, (char *const *)args, env);
    close(in[0]);
    close(out[1]);
    close(code[0]);
    if (rc != 0) return [NSString stringWithFormat:@"Apple's Python did not start: %s.", strerror(rc)];

    write_all(code[1], program, size);   /* a child that ended early has said nothing: the loop below finds that */
    close(code[1]);
    FILE *said = fdopen(out[0], "r");
    char *line = NULL;
    size_t room = 0;
    BOOL done = NO, started = NO;
    while (said && !done && getline(&line, &room, said) > 0) {
        NSData *data = [NSData dataWithBytes:line length:strlen(line)];
        NSDictionary *frame = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![frame isKindOfClass:[NSDictionary class]]) break;
        if (testing) {
            done = frame[@"ready"] != nil;
            if (!done) break;
        } else if (frame[@"ask"]) {
            BOOL yes = ask(frame);
            write_all(in[1], yes ? "yes\n" : "no\n", yes ? 4 : 3);
            done = !yes;
            started = yes;
        } else if (frame[@"show"]) {
            show(text_in(frame, @"show"), text_in(frame, @"text"));
            done = YES;
        } else {
            break;
        }
    }
    free(line);
    close(in[1]);
    if (said) fclose(said);
    while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
    if (done) return nil;
    return started ? @"The reader stopped before it had an answer. If you changed your list, look at it: imessage-rig chats."
                   : @"The reader stopped before it asked. Nothing was opened.";
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        int fd;
        while ((fd = open("/dev/null", O_RDWR)) >= 0 && fd < 3) {}   /* no pipe gets 0, 1 or 2 */
        if (fd >= 0) close(fd);
        signal(SIGPIPE, SIG_IGN);
        if (chdir("/") != 0) return 1;
        BOOL testing = argc == 2 && strcmp(argv[1], "--self-test") == 0;
        if (!testing) start_app();
        NSString *why = session(argc, argv, testing);
        if (why && !testing) show(@"Regatta Messages", why);
        if (why && testing) fprintf(stderr, "%s\n", why.UTF8String);   /* agy-kit's row shows it */
        return testing && why ? 1 : 0;
    }
}
