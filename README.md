# Open Steam Big Picture With Controller's Guide Button

A background utility for Windows and Linux that lets you open and close Steam
Big Picture mode using your Xbox controller's Guide button

## What it does

- **Double-press** the Xbox button → opens Steam Big Picture mode
- **Triple-press** the Xbox button → closes Big Picture
- A single press does nothing
- Each action has haptic feedback
- A tray icon lets you turn it off and on, or quit
- It starts automatically when you log in

## Install

**Windows** (PowerShell):

```powershell
irm https://raw.githubusercontent.com/Fifth-Charmation-of-a-Name/Open-Close-steam-big-picture-with-controller/main/install.ps1 | iex
```

**Linux** (terminal, as your normal user):

```bash
git clone https://github.com/Fifth-Charmation-of-a-Name/Open-Close-steam-big-picture-with-controller
cd Open-Close-steam-big-picture-with-controller
bash ./install.sh
```

On Linux it installs to `/opt/big-picture-controller` and appears in your app
menu as **Big Picture Controller**, so you can start it again after quitting.
The cloned folder can be deleted afterwards.

## Uninstall

**Windows:**

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Fifth-Charmation-of-a-Name/Open-Close-steam-big-picture-with-controller/main/install.ps1))) -Uninstall
```

**Linux:**

Run this from the cloned folder (clone it again if you deleted it):

```bash
bash ./install.sh --uninstall
```

## Notes

- Windows installs Python through `winget` if it is missing.
- Linux asks for your password to install.
- GNOME needs the AppIndicator extension to show the tray icon (Ubuntu
  includes it). On Linux, click the icon to open its menu.
- On some Linux desktops the leftover Steam window may not close.
- Logs: `%LOCALAPPDATA%\big-picture-controller\app.log` on Windows,
  `~/.local/state/big-picture-controller.log` on Linux.
