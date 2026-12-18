# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""Compare web packaging for the same variable font without subsetting."""
from pathlib import Path
from fontTools.ttLib import TTFont

source = Path(__file__).with_name("SilentWay-Variable.ttf")
print(source.name, source.stat().st_size)
for flavor in ("woff", "woff2"):
    font = TTFont(source, recalcTimestamp=False)
    font.flavor = flavor
    output = source.with_suffix("." + flavor)
    font.save(output)
    print(output.name, output.stat().st_size)
