"""Windows OCR for a user-selected rectangle, with an offline Arabic display."""
import base64
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata

from PIL import Image, ImageChops, ImageDraw, ImageFont

import arabic_display

OCR_COMMAND = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] > $null
[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime] > $null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime] > $null
[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime] > $null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] > $null
[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime] > $null
[Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime] > $null
$script:task = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await($operation, $type) {
    $pending = $script:task.MakeGenericMethod($type).Invoke($null,@($operation))
    $pending.GetAwaiter().GetResult()
}
$language = [Windows.Globalization.Language]::new('en-US')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
if ($null -eq $engine) { throw 'English OCR is unavailable in Windows' }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:GTS_OCR_INPUT_FILE)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
if ($env:GTS_OCR_REGIONS -eq '1') {
    $lines = @($result.Lines | ForEach-Object {
        $words = @($_.Words)
        if ($words.Count) {
            $left = ($words | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum
            $top = ($words | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum
            $right = ($words | ForEach-Object { $_.BoundingRect.Right } | Measure-Object -Maximum).Maximum
            $bottom = ($words | ForEach-Object { $_.BoundingRect.Bottom } | Measure-Object -Maximum).Maximum
            [pscustomobject]@{ text=$_.Text; box=@($left,$top,$right,$bottom) }
        }
    })
    [Console]::Write((ConvertTo-Json -InputObject $lines -Compress -Depth 4))
} else { [Console]::Write($result.Text) }
$bitmap.Dispose()
$stream.Dispose()
"""



def read_english(image, *, regions=False):
    return read_text(image, language='en-US', regions=regions)


def read_text(image, *, language='ar-SA', regions=False):
    if language not in {'en-US', 'ar-SA'}:
        raise ValueError('Unsupported Windows OCR language.')
    argument = base64.b64encode(OCR_COMMAND.replace("'en-US'", repr(language)).encode('utf-16-le')).decode('ascii')
    with tempfile.TemporaryDirectory(prefix="gts-screen-") as folder:
        path = Path(folder) / "screen.png"
        multiplier = min(3.0, 2200 / max(image.size))
        if regions: multiplier = 1.0
        if multiplier > 1.15:
            image = image.resize(tuple(round(side * multiplier) for side in image.size), Image.Resampling.LANCZOS)
        image.save(path)
        environment = {**os.environ, "GTS_OCR_INPUT_FILE": str(path.resolve()), "GTS_OCR_REGIONS": "1" if regions else "0"}
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", argument],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10, check=False,
        )
        if completed.returncode:
            raise RuntimeError("Windows OCR could not read the capture.")
        return completed.stdout.decode("utf-8-sig", "replace").strip()


def region_changed(previous, current):
    if previous is None or previous.size != current.size:
        return True
    first = previous.convert("L").resize((48, 24))
    second = current.convert("L").resize((48, 24))
    changed = sum(ImageChops.difference(first, second).histogram()[9:])
    return changed >= 6


def phrase_key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def lookup_entries(entries):
    result = {}
    ambiguous = set()
    for entry in entries:
        if entry.status != "approved" or not entry.target:
            continue
        key = phrase_key(entry.source)
        prior = result.setdefault(key, entry.target)
        if prior != entry.target:
            ambiguous.add(key)
    return {key: target for key, target in result.items() if key not in ambiguous}


def screen_card(text, width):
    face = ImageFont.truetype(str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"), 26)
    measure = lambda logical: face.getlength(arabic_display.visual_run(logical))
    source = arabic_display.wrap_logical_lines(text, measure, width - 30)
    rows = [arabic_display.visual_run(line) for line in source.splitlines()] or [""]
    surface = Image.new("RGB", (width, 36 * len(rows) + 22), "#141821")
    draw = ImageDraw.Draw(surface)
    for index, line in enumerate(rows):
        draw.text((width - 15, 13 + index * 36), line, anchor="rt", fill="#ffffff", font=face)
    return surface
