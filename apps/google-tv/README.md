# BiTV for Google TV

This is a native Google TV / Android TV client. It talks only to the BiTV API on the computer.

## Build

```bash
cd apps/google-tv
./gradlew assembleDebug
```

APK: `app/build/outputs/apk/debug/app-debug.apk`

## Install

1. On the TV, enable developer options and wireless debugging.
2. Install the APK.
3. Open BiTV and enter the computer API URL, for example `http://192.168.1.123:8090`.

The computer must keep the API and Web app running, and both must listen on the local network.
