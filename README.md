# Chonky Aquarium 🐟

Native mobile app (Python + Flet).

## 1. Run on desktop (for testing)

```bash
pip install -r requirements.txt
flet run main.py
```

## 2. Run on your phone (instant, no build needed)

1. Install **Flet** app from Play Store / App Store
2. On your PC:
   ```bash
   flet run --android main.py
   ```
3. Scan the QR code with the Flet app

## 3. Build standalone Android APK

Needs Android SDK (Flet auto-installs on first build):

```bash
pip install flet
flet build apk
```

APK output: `build/apk/app-release.apk`

## 4. Build for iOS (macOS only)

```bash
flet build ipa
```

## Upgrading code quality — what changed vs HTML

| HTML version | Python (Flet) version |
|---|---|
| Global mutable state | Encapsulated in `AppState` |
| `setInterval` scattered | One async `main_loop` at 30fps |
| `localStorage` JSON | Flet `page.client_storage` (native) |
| `prompt()` / `confirm()` | Inline TextField + native AlertDialog |
| CSS custom fonts | `page.fonts` (system native rendering) |
| Fixed pixel sizes | Responsive to `page.width` |
| Swipe gesture via touch events | Animated `Container.right` (native) |
| `requestAnimationFrame` for fish | Async tick loop with `page.update()` |
| No error handling | Every storage/animation call wrapped |