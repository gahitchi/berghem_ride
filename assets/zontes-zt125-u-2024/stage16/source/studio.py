from pathlib import Path
D=Path(__file__).resolve().parents[1]
src=(D.parent/'phase-ii/source/studio.py').read_text().replace('BASE=Path(__file__).resolve().parents[1]','BASE=D')
exec(compile(src,'studio.py','exec'))
