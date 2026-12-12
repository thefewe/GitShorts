[app]
title = GitShorts
package.name = gitshorts
package.domain = org.gitshorts
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 0.1
requirements = python3,kivy==2.3.0,pyjnius,certifi,openssl
orientation = portrait
fullscreen = 0

[android]
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1