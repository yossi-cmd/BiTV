#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void fail(const char *message) {
    fprintf(stderr, "BiTV: %s\n", message);
    exit(1);
}

int main(int argc, char **argv) {
    char raw[PATH_MAX];
    uint32_t size = sizeof(raw);
    if (_NSGetExecutablePath(raw, &size) != 0) {
        fail("cannot resolve executable path");
    }

    char executable[PATH_MAX];
    if (!realpath(raw, executable)) {
        fail("cannot resolve executable");
    }

    char macos_dir[PATH_MAX];
    strncpy(macos_dir, executable, sizeof(macos_dir) - 1);
    macos_dir[sizeof(macos_dir) - 1] = '\0';
    char *slash = strrchr(macos_dir, '/');
    if (!slash) {
        fail("invalid app layout");
    }
    *slash = '\0';

    char payload[PATH_MAX];
    snprintf(payload, sizeof(payload), "%s/../Resources/payload", macos_dir);
    char root[PATH_MAX];
    if (!realpath(payload, root)) {
        fail("payload is missing");
    }

    char python[PATH_MAX];
    char desktop[PATH_MAX];
    char path_env[PATH_MAX * 2];
    snprintf(python, sizeof(python), "%s/runtime/python/bin/python3", root);
    snprintf(desktop, sizeof(desktop), "%s/apps/desktop", root);
    snprintf(
        path_env,
        sizeof(path_env),
        "%s/runtime/python/bin:%s/runtime/node/bin:%s",
        root,
        root,
        getenv("PATH") ? getenv("PATH") : "/usr/bin:/bin"
    );

    setenv("BITV_ROOT", root, 1);
    setenv("PATH", path_env, 1);
    if (chdir(desktop) != 0) {
        fail("cannot enter desktop folder");
    }

    char **args = calloc((size_t)argc + 3, sizeof(char *));
    if (!args) {
        fail("out of memory");
    }
    args[0] = python;
    args[1] = "-m";
    args[2] = "bitv_desktop";
    for (int i = 1; i < argc; i++) {
        args[i + 2] = argv[i];
    }
    execv(python, args);
    fail("cannot start bundled Python");
    return 1;
}
