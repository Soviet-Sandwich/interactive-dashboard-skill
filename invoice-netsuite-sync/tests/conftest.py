import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

FIXTURES = Path(__file__).parent / "fixtures"
# An outside-counsel statement: this period's charges on top of an unpaid balance.
STATEMENT = FIXTURES / "Harlow_Brandt_Outside_Exp._48123.pdf"
# A plain invoice with no balance section, in a Flate-compressed content stream.
PLAIN = FIXTURES / "sonora-field-services-SF-20416.pdf"
