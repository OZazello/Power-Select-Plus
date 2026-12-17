# Power Select Plus

Build with Python 3.11 or newer from the project root. Upload the same ZIP to both release channels.

```powershell
py tools/build_release.py
$zip = (Resolve-Path dist/Power_Select_Plus_v1.0.5.zip).Path
$env:BLENDER_USER_RESOURCES = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
$env:BLENDER_USER_SCRIPTS = Join-Path $env:BLENDER_USER_RESOURCES 'scripts'
blender -b --factory-startup --command extension validate $zip
blender -b --factory-startup --command extension install-file -r user_default -e $zip
blender --disable-autoexec --python-exit-code 1 --python tests/test_extension.py
```

Check for "Extension smoke passed" and no tracebacks. Run tests only in a disposable profile.

[Listing](listing.md) · [Preview](preview.png) · [Thumbnail](thumbnail.png)
