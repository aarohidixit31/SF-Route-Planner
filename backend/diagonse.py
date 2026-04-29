# backend/diagnose.py
# Reads your CSV and prints exact column names + first row
# No external libraries needed

with open("routes_data.csv", "rb") as f:
    raw = f.read(500)

# Try to decode cleanly
for enc in ["utf-8-sig", "cp1252", "latin-1", "utf-8"]:
    try:
        text = raw.decode(enc)
        lines = text.splitlines()
        print(f"✅ Decoded with: {enc}")
        print(f"\n--- Header row ---")
        print(lines[0])
        print(f"\n--- First data row ---")
        if len(lines) > 1:
            print(lines[1])
        break
    except Exception as e:
        print(f"❌ {enc} failed: {e}")