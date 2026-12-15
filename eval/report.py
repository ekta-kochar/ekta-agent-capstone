"""Render reproducible 16:9 PNG charts from two saved benchmark runs."""
import json
from statistics import median
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from eval.cloud import HERE, cases

NAVY, GREEN, BLUE, MUTED = "#132E45", "#08796D", "#3565A2", "#51667A"
GRAY = "#DEE8EF"
OUT = HERE / "plots"


def font(size, bold=False):
    for name in ("/System/Library/Fonts/Supplemental/Arial" + (" Bold" if bold else "") + ".ttf",
                 "DejaVuSans" + ("-Bold" if bold else "") + ".ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise RuntimeError("Install Arial or DejaVu Sans for plots")


def canvas(title, note):
    image = Image.new("RGB", (1440, 810), "#F6F9FB")
    d = ImageDraw.Draw(image)

    def label(x, y, text, size=23, color=NAVY, bold=False, align="lm"):
        d.text((x, y), str(text), font=font(size, bold), fill=color, anchor=align)

    label(62, 48, "SKILLALIGN AI     /     AUTOMATED EVALUATION", 20, GREEN, True)
    label(62, 108, title, 43, NAVY, True)
    label(62, 764, note, 21, MUTED)
    return image, d, label


def aggregate(rows):
    scores = [r["scores"] for r in rows.values()]
    tp, fp, fn = (sum(s.get(k, 0) for s in scores) for k in ("tp", "fp", "fn"))
    return [("Precision", tp, tp+fp), ("Recall", tp, tp+fn),
            ("F1", 2*tp, 2*tp+fp+fn)]


def report(before, after):
    OUT.mkdir(exist_ok=True)
    gold = {case["id"]: case for case in cases()}
    old, new = before["rows"], after["rows"]
    if set(old) != set(new) or set(new) != set(gold):
        raise ValueError("All 15 rows required in both runs")
    image, d, text = canvas("Skill extraction and workflow outcomes",
        "Two blank files count as expected rejections. Targeting checks skill labels and question counts only.")
    for i, (name, n, m) in enumerate(aggregate(new)):
        x = 62 + 448*i
        d.rounded_rectangle((x, 162, x+415, 263), 16, fill=NAVY)
        text(x+24, 213, name, 26, "white")
        text(x+388, 213, f"{n/m:.1%}", 35, "#91E9D0", True, "rm")
    text(62, 310, "Pass counts", 23, MUTED, True)
    text(1080, 310, "Before", 22, BLUE, True)
    text(1250, 310, "After", 22, GREEN, True)
    groups = [("Score or expected status","coverage_exact"), ("Matched set","matched_skills"),
              ("Missing set","missing_skills"), ("Valid preparation sheet","schema_valid"),
              ("Question targeting","question_targeting"), ("Expected completion","completed")]
    for i, (title, key) in enumerate(groups):
        y = 365 + 64*i
        text(62, y, title, 24, NAVY, True)
        for j, (run, color) in enumerate(((old, BLUE), (new, GREEN))):
            ids = [k for k in gold if key in run[k]["scores"] and not (
                key == "schema_valid" and gold[k]["expected"]["status"] == "empty_input")]
            passed = sum(run[k]["scores"][key] for k in ids)
            top = y-16+19*j
            d.rounded_rectangle((451,top,1005,top+13),6,fill=GRAY)
            if passed:
                d.rounded_rectangle((451,top,451+554*passed/len(ids),top+13),6,fill=color)
            text(1080+j*170,y,f"{passed} / {len(ids)}",24,color,True)
    image.save(OUT / "quality.png")
    image, d, text = canvas("Execution cost by case",
        "Corrected run  /  Wall time includes MCP startup. Blank files stop before inference. Model usage is reported by Ollama.")
    text(62,166,"Case",22,MUTED,True)
    for i,(key,title,color) in enumerate([("seconds","Seconds",GREEN),("tokens","Tokens",BLUE)]):
        x=490+464*i
        text(x,166,title,22,color,True)
        maximum=max((r[key] or 0) for r in new.values()) or 1
        for j,(case,rec) in enumerate(gold.items()):
            y=210+35*j
            if not i:
                text(62,y,case,19,MUTED,True)
                text(135,y,rec["scenario"],21)
            value=new[case][key]
            d.rectangle((x,y-7,x+325,y+7),fill=GRAY)
            if value:
                d.rectangle((x,y-7,x+325*value/maximum,y+7),fill=color)
            show = "N/A" if value is None else f"{value:.2f}" if not i else str(value)
            text(x+405,y,show,21,NAVY,True,"rm")
    image.save(OUT / "runtime.png")
    for run in (old,new):
        seconds=[r["seconds"] for r in run.values()]
        print(aggregate(run), "total, mean, median, tokens",sum(seconds),sum(seconds)/len(seconds),
              median(seconds),sum(r["tokens"] for r in run.values() if r["tokens"] is not None))
        for title,key in groups:
            print(title,sum(r["scores"].get(key,0) for r in run.values()))


if __name__ == "__main__":
    report(*(json.loads(Path(p).read_text()) for p in sys.argv[1:]))
