"""导入演示数据（4 张元素知识卡 + 3 道示例题）。

用法：启动服务后运行 `python scripts/seed_demo.py`。
数据来自本脚本内置的示例内容，可用后台编辑或删除；重复运行只会更新变更。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.getenv("BASE", "http://127.0.0.1:8000").rstrip("/")


def env_value(key: str) -> str:
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return os.getenv(key, "")


def post(path: str, body, token: str):
    req = urllib.request.Request(BASE + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw


def element(symbol, name, z, period, group, block, category, summary, physical=None, valences=None,
            chem=None, reactions=None, compounds=None, occurrence=None, uses=None, points=None, pitfalls=None,
            tips=None, tags=None):
    return {
        "symbol": symbol, "name": name, "atomicNumber": z, "period": period, "group": group, "block": block,
        "category": category, "summary": summary, "physicalProperties": physical or [],
        "commonValences": valences or [], "chemicalProperties": chem or [], "reactions": reactions or [],
        "compounds": compounds or [], "occurrence": occurrence or [], "preparation": [],
        "uses": uses or [], "competitionPoints": points or [], "pitfalls": pitfalls or [],
        "memoryTips": tips or [], "tags": tags or ["演示数据"], "status": "published",
    }


ELEMENTS = [
    element(
        "H", "氢", 1, 1, 1, "s", "非金属",
        "宇宙中含量最丰富的元素，也是最轻的元素；单质氢气无色无味、密度最小、可燃。",
        physical=[{"label": "常温状态", "value": "气体", "note": "密度最小的气体"}],
        valences=["+1", "-1"],
        chem=[{"label": "可燃性", "description": "氢气在空气或氧气中燃烧生成水，放出大量热。"},
              {"label": "还原性", "description": "可还原某些金属氧化物，如氧化铜。"}],
        reactions=[{"reactants": "氢气 + 氧气", "conditions": "点燃", "phenomena": "淡蓝色火焰，生成水",
                    "equation": "2H₂ + O₂ —点燃→ 2H₂O", "valenceChange": "H: 0 → +1"}],
        compounds=[{"name": "水", "formula": "H₂O"}, {"name": "过氧化氢", "formula": "H₂O₂"}],
        occurrence=["宇宙中丰度最高的元素", "水、烃类等化合物中", "少量以 H₂ 存在于天然气等中"],
        uses=["合成氨", "氢氧燃料电池", "冶炼金属的保护气", "火箭燃料"],
        points=["燃烧产物只有水，是清洁燃料", "氢气验纯：点燃前必须检验纯度"],
        pitfalls=["\"氢\"指元素，\"氢气\"指单质，不能混淆", "氢原子质子数为 1，最外层 1 个电子，既可得电子也可失电子"],
        tips=["最简单的元素：1 个质子 + 1 个电子", "位置：第一周期、第 IA 族、s 区"],
        tags=["演示数据", "非金属", "气体"],
    ),
    element(
        "C", "碳", 6, 2, 14, "p", "非金属",
        "构成有机物骨架的核心元素，单质存在金刚石、石墨、富勒烯等多种同素异形体。",
        physical=[{"label": "同素异形体", "value": "金刚石、石墨、C₆₀ 等", "note": "物理性质差异大"}],
        valences=["+4", "+2", "-4"],
        chem=[{"label": "可燃性", "description": "充分燃烧生成 CO₂，不充分燃烧生成 CO。"},
              {"label": "还原性", "description": "高温下可还原氧化铜等金属氧化物。"}],
        reactions=[{"reactants": "碳 + 氧气", "conditions": "充分燃烧", "phenomena": "生成使澄清石灰水变浑浊的气体",
                    "equation": "C + O₂ —点燃→ CO₂", "valenceChange": "C: 0 → +4"},
                   {"reactants": "碳 + 氧化铜", "conditions": "高温", "phenomena": "黑色粉末变红，生成使石灰水变浑浊的气体",
                    "equation": "C + 2CuO —高温→ 2Cu + CO₂↑", "valenceChange": "C: 0 → +4；Cu: +2 → 0"}],
        compounds=[{"name": "二氧化碳", "formula": "CO₂"}, {"name": "一氧化碳", "formula": "CO"},
                   {"name": "甲烷", "formula": "CH₄"}],
        occurrence=["金刚石、石墨等单质", "煤、石油、天然气、碳酸盐、有机物中"],
        uses=["金刚石用于切割和装饰", "石墨用于电极、铅笔芯、润滑剂", "碳单质作还原剂"],
        points=["同素异形体结构不同导致性质差异", "碳还原氧化铜是炼铜的经典实验"],
        pitfalls=["金刚石与石墨物理性质不同，化学性质相似", "CO 有毒而 CO₂ 无毒，两者性质差异明显"],
        tips=["碳在周期表中第 2 周期第 IVA 族", "有机物骨架通常为碳链或碳环"],
        tags=["演示数据", "非金属", "有机物"],
    ),
    element(
        "O", "氧", 8, 2, 16, "p", "非金属",
        "地壳中含量最高的元素，单质氧气支持燃烧和呼吸，是生命活动的基础。",
        physical=[{"label": "常温状态", "value": "气体", "note": "密度略大于空气，不易溶于水"}],
        valences=["-2", "-1"],
        chem=[{"label": "支持燃烧", "description": "能使带火星木条复燃，可与多种物质发生氧化反应。"},
              {"label": "氧化性", "description": "与金属、非金属反应生成氧化物。"}],
        reactions=[{"reactants": "磷 + 氧气", "conditions": "点燃", "phenomena": "产生大量白烟",
                    "equation": "4P + 5O₂ —点燃→ 2P₂O₅", "valenceChange": "P: 0 → +5；O: 0 → -2"},
                   {"reactants": "氢气 + 氧气", "conditions": "点燃", "phenomena": "淡蓝色火焰，生成水",
                    "equation": "2H₂ + O₂ —点燃→ 2H₂O", "valenceChange": "H: 0 → +1；O: 0 → -2"}],
        compounds=[{"name": "水", "formula": "H₂O"}, {"name": "二氧化碳", "formula": "CO₂"},
                   {"name": "氧化铁", "formula": "Fe₂O₃"}],
        occurrence=["空气（约占体积 21%）", "地壳中的氧化物和硅酸盐", "水"],
        uses=["医疗急救供氧", "炼钢", "气焊", "航空航天"],
        points=["氧气的检验：带火星木条复燃", "空气中氧气体积分数约 21%"],
        pitfalls=["氧气支持燃烧但本身不燃烧", "氧原子最外层 6 个电子，易得 2 个电子形成 O²⁻"],
        tips=["O₂ 的两个氧原子构成双原子分子", "空气中氮气约占 78%，氧气约占 21%"],
        tags=["演示数据", "非金属", "气体"],
    ),
    element(
        "Na", "钠", 11, 3, 1, "s", "碱金属",
        "银白色质软的活泼金属，密度比水小，常温下与水剧烈反应生成氢氧化钠和氢气。",
        physical=[{"label": "常温状态", "value": "固体", "note": "新切面银白色有光泽，很快变暗"}],
        valences=["+1"],
        chem=[{"label": "与水反应", "description": "浮、熔、游、响、红，生成强碱 NaOH。"},
              {"label": "强还原性", "description": "在空气中易被氧化，需保存在煤油中。"}],
        reactions=[{"reactants": "钠 + 水", "conditions": "常温", "phenomena": "浮在水面，熔成小球，四处游动，发出嘶嘶声，溶液变红",
                    "equation": "2Na + 2H₂O → 2NaOH + H₂↑", "valenceChange": "Na: 0 → +1；H: +1 → 0"}],
        compounds=[{"name": "氯化钠", "formula": "NaCl"}, {"name": "氢氧化钠", "formula": "NaOH"},
                   {"name": "过氧化钠", "formula": "Na₂O₂"}],
        occurrence=["以 NaCl 等形式存在于海水、盐湖和岩盐中", "天然不以单质存在"],
        uses=["制取多种钠化合物", "钠钾合金作导热剂", "高压钠灯", "冶炼钛等金属的还原剂"],
        points=["钠与水反应现象：浮、熔、游、响、红", "钠的焰色反应为黄色"],
        pitfalls=["钠不能置换出水中的氢后继续以单质存在，要写出完整产物 NaOH", "保存钠不能用石蜡油以外的水等"],
        tips=["Na 的原子序数 11，第 3 周期第 IA 族", "焰色反应：钠——黄色"],
        tags=["演示数据", "碱金属", "固体"],
    ),
]

QUESTIONS = [
    {
        "id": "q-demo-001", "title": "银白色金属的“水中芭蕾”",
        "surface": ["它是一片银白色的金属，用小刀就能切开，切面很快失去光泽。",
                    "把它投入水中，它会浮在水面上，熔成一个闪亮的小球四处游动，发出嘶嘶声；滴入酚酞后溶液变红。"],
        "difficulty": "easy", "tags": ["演示数据", "反应现象"], "relatedElements": ["Na", "Li", "K"],
        "hints": [{"level": 1, "text": "它是第三周期的第 IA 族元素，原子序数为 11。", "cost": 10},
                  {"level": 2, "text": "它的焰色反应是黄色，保存时要放在煤油中。", "cost": 20}],
        "presetQuestions": [
            {"id": "p1", "text": "它在常温下是固体吗？", "answer": "yes"},
            {"id": "p2", "text": "它需要加热才能和水反应吗？", "answer": "no"},
            {"id": "p3", "text": "它属于碱金属元素吗？", "answer": "yes"},
        ],
        "answer": {"symbol": "Na", "name": "钠", "atomicNumber": 11},
        "explanation": ["汤底是金属钠。", "密度比水小所以浮；反应放热使熔点低的钠熔成小球；生成氢气推动小球游动并发出嘶嘶声；生成氢氧化钠使酚酞变红。"],
        "cardUnlock": "after_solve", "scoring": {"base": 100, "wrongGuessPenalty": 5, "maxAttempts": 0},
        "status": "published", "source": "演示数据",
    },
    {
        "id": "q-demo-002", "title": "让木条重新燃烧的气体",
        "surface": ["它是一种无色无味的气体，大约占空气体积的五分之一。",
                    "把带火星的木条伸进盛有它的集气瓶里，木条立刻复燃，发出明亮的火焰。"],
        "difficulty": "easy", "tags": ["演示数据", "气体检验"], "relatedElements": ["O", "N", "C"],
        "hints": [{"level": 1, "text": "它是地壳中含量最高的元素组成的单质。", "cost": 10},
                  {"level": 2, "text": "它的分子由两个氧原子构成。", "cost": 20}],
        "presetQuestions": [
            {"id": "p1", "text": "它能支持燃烧吗？", "answer": "yes"},
            {"id": "p2", "text": "它在空气中含量最高吗？", "answer": "no"},
            {"id": "p3", "text": "它本身可以燃烧吗？", "answer": "no"},
        ],
        "answer": {"symbol": "O", "name": "氧", "atomicNumber": 8},
        "explanation": ["汤底是氧气（O₂）。", "氧气约占空气体积的 21%，能支持燃烧，使带火星的木条复燃；氧气本身不能燃烧，是助燃剂。"],
        "cardUnlock": "after_solve", "scoring": {"base": 100, "wrongGuessPenalty": 5, "maxAttempts": 0},
        "status": "published", "source": "演示数据",
    },
    {
        "id": "q-demo-003", "title": "既柔软又耀眼的生命骨架",
        "surface": ["它的一种单质黑而柔软，轻轻一划就会在纸上留下灰黑色的痕迹。",
                    "它的另一种单质却坚硬无比，可以切割玻璃，被打磨后成为耀眼的宝石。",
                    "它是所有有机物共同的骨架，也是地壳中含量前几位的元素。"],
        "difficulty": "medium", "tags": ["演示数据", "同素异形体"], "relatedElements": ["C", "Si"],
        "hints": [{"level": 1, "text": "它的原子序数是 6，位于第二周期第 IVA 族。", "cost": 10},
                  {"level": 2, "text": "铅笔芯和钻石都是它的同素异形体。", "cost": 20}],
        "presetQuestions": [
            {"id": "p1", "text": "它是金属元素吗？", "answer": "no"},
            {"id": "p2", "text": "它的单质只有一种吗？", "answer": "no"},
            {"id": "p3", "text": "它是构成有机物骨架的主要元素吗？", "answer": "yes"},
        ],
        "answer": {"symbol": "C", "name": "碳", "atomicNumber": 6},
        "explanation": ["汤底是碳元素。", "石墨和金刚石是碳的两种同素异形体，结构不同导致物理性质差异很大；碳是构成有机物骨架的主要元素。"],
        "cardUnlock": "after_solve", "scoring": {"base": 100, "wrongGuessPenalty": 5, "maxAttempts": 0},
        "status": "published", "source": "演示数据",
    },
]


def main():
    etoken, qtoken = env_value("ELEMENT_UPLOAD_TOKEN"), env_value("QUESTION_UPLOAD_TOKEN")
    assert etoken and qtoken, "缺少 .env 令牌"
    print("上传元素知识卡：")
    code, res = post("/api/elements/batch", {"mode": "upsert", "items": ELEMENTS}, etoken)
    print("  HTTP", code, res.get("summary") if isinstance(res, dict) else res)
    for it in (res.get("items", []) if isinstance(res, dict) else []):
        if it.get("status") == "error":
            print("  [错误]", it.get("key"), it.get("errors"))
    print("上传题目：")
    code, res = post("/api/questions/batch", {"mode": "upsert", "items": QUESTIONS}, qtoken)
    print("  HTTP", code, res.get("summary") if isinstance(res, dict) else res)
    for it in (res.get("items", []) if isinstance(res, dict) else []):
        if it.get("status") == "error":
            print("  [错误]", it.get("id"), it.get("errors"))
    print("完成。现在打开", BASE)


if __name__ == "__main__":
    sys.exit(0 if main() is None else 1)
