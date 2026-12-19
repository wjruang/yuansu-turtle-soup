"""元素基准表：用于校验真实元素与覆盖统计。

字段：符号|中文名|英文名|原子序数|周期|族|区|类别
族为 "-" 表示不适用；类别使用站点统一的中文分类。
"""
from __future__ import annotations

_RAW = """
H|氢|Hydrogen|1|1|1|s|非金属
He|氦|Helium|2|1|18|s|稀有气体
Li|锂|Lithium|3|2|1|s|碱金属
Be|铍|Beryllium|4|2|2|s|碱土金属
B|硼|Boron|5|2|13|p|类金属
C|碳|Carbon|6|2|14|p|非金属
N|氮|Nitrogen|7|2|15|p|非金属
O|氧|Oxygen|8|2|16|p|非金属
F|氟|Fluorine|9|2|17|p|卤素
Ne|氖|Neon|10|2|18|p|稀有气体
Na|钠|Sodium|11|3|1|s|碱金属
Mg|镁|Magnesium|12|3|2|s|碱土金属
Al|铝|Aluminium|13|3|13|p|主族金属
Si|硅|Silicon|14|3|14|p|类金属
P|磷|Phosphorus|15|3|15|p|非金属
S|硫|Sulfur|16|3|16|p|非金属
Cl|氯|Chlorine|17|3|17|p|卤素
Ar|氩|Argon|18|3|18|p|稀有气体
K|钾|Potassium|19|4|1|s|碱金属
Ca|钙|Calcium|20|4|2|s|碱土金属
Sc|钪|Scandium|21|4|3|d|过渡金属
Ti|钛|Titanium|22|4|4|d|过渡金属
V|钒|Vanadium|23|4|5|d|过渡金属
Cr|铬|Chromium|24|4|6|d|过渡金属
Mn|锰|Manganese|25|4|7|d|过渡金属
Fe|铁|Iron|26|4|8|d|过渡金属
Co|钴|Cobalt|27|4|9|d|过渡金属
Ni|镍|Nickel|28|4|10|d|过渡金属
Cu|铜|Copper|29|4|11|d|过渡金属
Zn|锌|Zinc|30|4|12|d|过渡金属
Ga|镓|Gallium|31|4|13|p|主族金属
Ge|锗|Germanium|32|4|14|p|类金属
As|砷|Arsenic|33|4|15|p|类金属
Se|硒|Selenium|34|4|16|p|非金属
Br|溴|Bromine|35|4|17|p|卤素
Kr|氪|Krypton|36|4|18|p|稀有气体
Rb|铷|Rubidium|37|5|1|s|碱金属
Sr|锶|Strontium|38|5|2|s|碱土金属
Y|钇|Yttrium|39|5|3|d|过渡金属
Zr|锆|Zirconium|40|5|4|d|过渡金属
Nb|铌|Niobium|41|5|5|d|过渡金属
Mo|钼|Molybdenum|42|5|6|d|过渡金属
Tc|锝|Technetium|43|5|7|d|过渡金属
Ru|钌|Ruthenium|44|5|8|d|过渡金属
Rh|铑|Rhodium|45|5|9|d|过渡金属
Pd|钯|Palladium|46|5|10|d|过渡金属
Ag|银|Silver|47|5|11|d|过渡金属
Cd|镉|Cadmium|48|5|12|d|过渡金属
In|铟|Indium|49|5|13|p|主族金属
Sn|锡|Tin|50|5|14|p|主族金属
Sb|锑|Antimony|51|5|15|p|类金属
Te|碲|Tellurium|52|5|16|p|类金属
I|碘|Iodine|53|5|17|p|卤素
Xe|氙|Xenon|54|5|18|p|稀有气体
Cs|铯|Caesium|55|6|1|s|碱金属
Ba|钡|Barium|56|6|2|s|碱土金属
La|镧|Lanthanum|57|6|3|f|镧系元素
Ce|铈|Cerium|58|6|-|f|镧系元素
Pr|镨|Praseodymium|59|6|-|f|镧系元素
Nd|钕|Neodymium|60|6|-|f|镧系元素
Pm|钷|Promethium|61|6|-|f|镧系元素
Sm|钐|Samarium|62|6|-|f|镧系元素
Eu|铕|Europium|63|6|-|f|镧系元素
Gd|钆|Gadolinium|64|6|-|f|镧系元素
Tb|铽|Terbium|65|6|-|f|镧系元素
Dy|镝|Dysprosium|66|6|-|f|镧系元素
Ho|钬|Holmium|67|6|-|f|镧系元素
Er|铒|Erbium|68|6|-|f|镧系元素
Tm|铥|Thulium|69|6|-|f|镧系元素
Yb|镱|Ytterbium|70|6|-|f|镧系元素
Lu|镥|Lutetium|71|6|-|f|镧系元素
Hf|铪|Hafnium|72|6|4|d|过渡金属
Ta|钽|Tantalum|73|6|5|d|过渡金属
W|钨|Tungsten|74|6|6|d|过渡金属
Re|铼|Rhenium|75|6|7|d|过渡金属
Os|锇|Osmium|76|6|8|d|过渡金属
Ir|铱|Iridium|77|6|9|d|过渡金属
Pt|铂|Platinum|78|6|10|d|过渡金属
Au|金|Gold|79|6|11|d|过渡金属
Hg|汞|Mercury|80|6|12|d|过渡金属
Tl|铊|Thallium|81|6|13|p|主族金属
Pb|铅|Lead|82|6|14|p|主族金属
Bi|铋|Bismuth|83|6|15|p|主族金属
Po|钋|Polonium|84|6|16|p|主族金属
At|砹|Astatine|85|6|17|p|卤素
Rn|氡|Radon|86|6|18|p|稀有气体
Fr|钫|Francium|87|7|1|s|碱金属
Ra|镭|Radium|88|7|2|s|碱土金属
Ac|锕|Actinium|89|7|3|f|锕系元素
Th|钍|Thorium|90|7|-|f|锕系元素
Pa|镤|Protactinium|91|7|-|f|锕系元素
U|铀|Uranium|92|7|-|f|锕系元素
Np|镎|Neptunium|93|7|-|f|锕系元素
Pu|钚|Plutonium|94|7|-|f|锕系元素
Am|镅|Americium|95|7|-|f|锕系元素
Cm|锔|Curium|96|7|-|f|锕系元素
Bk|锫|Berkelium|97|7|-|f|锕系元素
Cf|锎|Californium|98|7|-|f|锕系元素
Es|锿|Einsteinium|99|7|-|f|锕系元素
Fm|镄|Fermium|100|7|-|f|锕系元素
Md|钔|Mendelevium|101|7|-|f|锕系元素
No|锘|Nobelium|102|7|-|f|锕系元素
Lr|铹|Lawrencium|103|7|-|f|锕系元素
Rf|𬬻|Rutherfordium|104|7|4|d|过渡金属
Db|𬭊|Dubnium|105|7|5|d|过渡金属
Sg|𬭳|Seaborgium|106|7|6|d|过渡金属
Bh|𬭛|Bohrium|107|7|7|d|过渡金属
Hs|𬭶|Hassium|108|7|8|d|过渡金属
Mt|鿏|Meitnerium|109|7|9|d|过渡金属
Ds|𫟼|Darmstadtium|110|7|10|d|过渡金属
Rg|𬬭|Roentgenium|111|7|11|d|过渡金属
Cn|鿔|Copernicium|112|7|12|d|过渡金属
Nh|鿭|Nihonium|113|7|13|p|主族金属
Fl|𫓧|Flerovium|114|7|14|p|主族金属
Mc|镆|Moscovium|115|7|15|p|主族金属
Lv|𫟷|Livermorium|116|7|16|p|主族金属
Ts|鿬|Tennessine|117|7|17|p|卤素
Og|鿫|Oganesson|118|7|18|p|稀有气体
"""

PERIODIC: list[dict] = []
for _line in _RAW.strip().splitlines():
    _s, _zh, _en, _z, _period, _group, _block, _cat = _line.split("|")
    PERIODIC.append(
        {
            "symbol": _s,
            "zh": _zh,
            "en": _en,
            "z": int(_z),
            "period": int(_period),
            "group": None if _group == "-" else int(_group),
            "block": _block,
            "category": _cat,
        }
    )

BY_Z = {d["z"]: d for d in PERIODIC}
BY_SYMBOL = {d["symbol"].upper(): d for d in PERIODIC}
_NAMES: dict[str, dict] = {}
for _d in PERIODIC:
    _NAMES[_d["zh"].strip().lower()] = _d
    _NAMES[_d["en"].strip().lower()] = _d
_NAMES.update(
    {
        "aluminum": BY_SYMBOL["AL"],
        "cesium": BY_SYMBOL["CS"],
        "sulphur": BY_SYMBOL["S"],
    }
)

CATEGORIES = ["碱金属", "碱土金属", "过渡金属", "主族金属", "类金属", "非金属", "卤素", "稀有气体", "镧系元素", "锕系元素"]
_CATEGORY_ALIASES = {
    "碱金属元素": "碱金属",
    "碱土金属元素": "碱土金属",
    "过渡金属元素": "过渡金属",
    "主族金属元素": "主族金属",
    "类金属元素": "类金属",
    "非金属元素": "非金属",
    "卤族元素": "卤素",
    "卤素元素": "卤素",
    "稀有气体元素": "稀有气体",
    "镧系": "镧系元素",
    "锕系": "锕系元素",
}


def get_by_symbol(symbol: object) -> dict | None:
    if not isinstance(symbol, str):
        return None
    return BY_SYMBOL.get(symbol.strip().upper())


def get_by_number(number: object) -> dict | None:
    try:
        n = int(number)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return BY_Z.get(n)


def get_by_name(name: object) -> dict | None:
    if not isinstance(name, str):
        return None
    n = name.strip().lower()
    if n.endswith("元素"):
        n = n[:-2].strip()
    return _NAMES.get(n)


def get_by_any(value: object) -> dict | None:
    if isinstance(value, int):
        return get_by_number(value)
    if isinstance(value, str):
        v = value.strip()
        if v.isdigit():
            return get_by_number(v)
        return get_by_symbol(v) or get_by_name(v)
    return None


def canonical_category(category: object) -> str | None:
    if not isinstance(category, str):
        return None
    c = category.strip()
    c = _CATEGORY_ALIASES.get(c, c)
    return c if c in CATEGORIES else None
