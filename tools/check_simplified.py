"""Authoring-time check: find simplified-only Chinese characters left in web/ (or any dir given).

Run: python3 tools/check_simplified.py [dir ...]
"""
import pathlib
import re
import sys

# Simplified characters (or simplified-preferred forms) that should not appear in traditional-Chinese text.
SIMPL = set(
    "万与专业丛东丝个为义乐习书产仅从仑价体余佣关内写军农决况准减凭击划则创别务动劳势区华单占卫厂历县参双发变"
    "号吨启员园国图圆场块坛坝处复学宁实审宫宽对尔层属屿岁岛峡币带帮并广应庙开异张归当录径总悬惯戏户护报择挡"
    "换据数断无时显晋暂术机条来构枢标栏树样桥楼槛气没沪浅测济浏湾湿滚滩点猫玛环现电画盖盘着矿码离积称筑简类"
    "粤红约级纬纽线细终绸猎倾鉴灾炉争独狭狮奖奥妆妇妈孙灭灯灵雾逢"  # first batch (already converted mostly)
    "娱制造设许"  # chars that slipped through the first pass
    "铂钣银锅锁锋锐闯闰闲阔阙队阳陈际陆陇陕雄雅集需霁静非面页顷项顾领风飞饮饰驻驾驶骄验骤鱼鲁鲜鳞鸟鸡鸣鸿鹅鹤"
    "麦黄黑齐"  # more possible slips
)
# NOTE: some chars above are identical in both scripts (e.g. 面, 需, 静, 非, 集, 雅, 雄, 逢, 齐, 黑, 黄*) — the
# check only flags chars that are genuinely simplified-only; this list errs on the side of reporting and a human
# (the author) reviews the hits.

def main():
    dirs = [pathlib.Path(d) for d in (sys.argv[1:] or ["web"])]
    bad = {}
    for d in dirs:
        for p in sorted(d.rglob("*")):
            if p.suffix not in (".js", ".html", ".css", ".py", ".md") or "data" in p.parts or ".venv" in p.parts:
                continue
            try:
                t = p.read_text(encoding="utf-8")
            except Exception:
                continue
            hits = sorted({c for c in t if c in SIMPL})
            if hits:
                bad[str(p)] = "".join(hits)
    for k, v in sorted(bad.items()):
        print(k, ":", v)
    print("files flagged:", len(bad))

if __name__ == "__main__":
    main()