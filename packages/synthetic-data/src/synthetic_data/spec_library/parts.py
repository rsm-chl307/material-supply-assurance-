"""Part numbers of the synthetic internal library: attributes, near-identical siblings, splits.

Every family has five groups of four parts. The parts of a group differ from its first part in
exactly one attribute, so a search has to tell a 2382 mm pane from a 2278 mm pane. Whole groups
belong to one query split (``dev`` / ``check`` / ``final``).

Each attribute value has the wording used in the documents and, per split, one English and one
Traditional Chinese wording a buyer might type. The wordings of the splits differ, so the
``final`` questions use expressions that never occur while a method is being chosen.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from synthetic_data.rng import rng_for

SPLITS = ("dev", "check", "final")
GROUP_SPLITS = ("dev", "dev", "check", "final", "final")
PREFIXES = ("GL", "EN", "AF", "CE", "JB")


@dataclass(frozen=True, slots=True)
class Value:
    value_id: str
    doc: str
    en: tuple[str, str, str]
    zh: tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class Attribute:
    name: str
    label: str
    values: tuple[Value, ...]
    only_if: tuple[str, str] | None = None  # (attribute, value) this attribute depends on

    def value(self, value_id: str) -> Value:
        return next(v for v in self.values if v.value_id == value_id)


@dataclass(frozen=True, slots=True)
class PartFamily:
    prefix: str
    noun: str
    nouns_en: tuple[str, str, str]
    nouns_zh: tuple[str, str, str]
    attributes: tuple[Attribute, ...]

    def attribute(self, name: str) -> Attribute:
        return next(a for a in self.attributes if a.name == name)


@dataclass(slots=True)
class Part:
    part_no: str
    prefix: str
    group: int
    split: str
    attributes: dict[str, str]
    title: str = ""
    differs_in: str | None = None
    lifecycle: str = ""
    revisions: list[str] = field(default_factory=list)


def _v(value_id: str, doc: str, en: str, zh: str) -> Value:
    e, z = en.split(" | "), zh.split(" | ")
    if len(e) != 3 or len(z) != 3:
        raise ValueError(f"{value_id}: needs three wordings per language")
    return Value(value_id, doc, (e[0], e[1], e[2]), (z[0], z[1], z[2]))


def _size(length: int, width: int) -> Value:
    a, b = f"{length}", f"{width}"
    return _v(
        f"{a}x{b}",
        f"{a} mm x {b} mm",
        f"{a}x{b} mm | {a} by {b} | length {a} mm, width {b} mm",
        f"{a}x{b} mm | {a}*{b} | 長 {a} mm、寬 {b} mm",
    )


def _mm(value: str, what_en: str, what_zh: str, doc: str) -> Value:
    return _v(
        value,
        f"{doc} {value} mm",
        f"{value} mm {what_en} | {what_en} {value} | {what_en} of {value} millimetres",
        f"{what_zh} {value} mm | {value} mm {what_zh} | {what_zh}要 {value} 毫米",
    )


FAMILIES: tuple[PartFamily, ...] = (
    PartFamily(
        "GL",
        "solar glass",
        ("solar glass", "PV glass", "module glass pane"),
        ("太陽能玻璃", "光電玻璃", "模組用玻璃"),
        (
            Attribute(
                "side",
                "Position in the module",
                (
                    _v(
                        "FRONT",
                        "front cover (light-receiving side)",
                        "front side | sun-facing side | cover on the light-receiving side",
                        "前板 | 正面用 | 受光面",
                    ),
                    _v(
                        "REAR",
                        "rear cover of a glass-glass module",
                        "rear side | back glass | backside of a dual-glass module",
                        "背板 | 背面用 | 雙玻模組的背側",
                    ),
                ),
            ),
            Attribute(
                "thickness",
                "Nominal thickness",
                tuple(_mm(t, "thickness", "厚度", "thickness") for t in ("1.6", "2.0", "3.2")),
            ),
            Attribute(
                "size",
                "Pane size",
                (
                    _size(2382, 1134),
                    _size(2278, 1134),
                    _size(2384, 1303),
                    _size(1762, 1134),
                    _size(2465, 1134),
                ),
            ),
            Attribute(
                "coating",
                "Anti-reflective coating",
                (
                    _v(
                        "SINGLE",
                        "single-layer anti-reflective coating",
                        "single AR coating | one AR layer | single-layer antireflection film",
                        "單層鍍膜 | 一層抗反射膜 | 單層 AR",
                    ),
                    _v(
                        "DOUBLE",
                        "double-layer anti-reflective coating",
                        "double AR coating | two AR layers | dual-layer antireflection film",
                        "雙層鍍膜 | 兩層抗反射膜 | 雙層 AR",
                    ),
                ),
                ("side", "FRONT"),
            ),
            Attribute(
                "holes",
                "Cable openings",
                (
                    _v(
                        "DRILLED",
                        "three drilled holes for the junction box leads",
                        "with 3 drilled holes | pre-drilled | with lead-out openings",
                        "有 3 個鑽孔 | 已鑽孔 | 有預留出線孔",
                    ),
                    _v(
                        "SOLID",
                        "no holes",
                        "without holes | undrilled | no lead-out openings",
                        "無鑽孔 | 不打孔 | 沒有出線孔",
                    ),
                ),
                ("side", "REAR"),
            ),
        ),
    ),
    PartFamily(
        "EN",
        "encapsulant film",
        ("encapsulant film", "encapsulation sheet", "lamination film"),
        ("封裝膠膜", "封裝膜", "層壓用膠膜"),
        (
            Attribute(
                "type",
                "Polymer",
                (
                    _v(
                        "POE",
                        "polyolefin elastomer (POE)",
                        "POE | polyolefin elastomer | pure POE",
                        "POE | 聚烯烴彈性體 | 純 POE",
                    ),
                    _v(
                        "EPE",
                        "co-extruded EVA/POE/EVA (EPE)",
                        "EPE | co-extruded EVA-POE-EVA | three-layer EPE",
                        "EPE | EVA/POE/EVA 共擠 | 三層共擠 EPE",
                    ),
                ),
            ),
            Attribute(
                "side",
                "Position in the module",
                (
                    _v(
                        "FRONT",
                        "between front glass and cells",
                        "front side | above the cells | light-receiving side",
                        "正面 | 電池上方 | 受光面",
                    ),
                    _v(
                        "REAR",
                        "between cells and rear cover",
                        "rear side | below the cells | backside",
                        "背面 | 電池下方 | 背側",
                    ),
                ),
            ),
            Attribute(
                "thickness",
                "Nominal thickness",
                tuple(
                    _mm(t, "thickness", "厚度", "thickness")
                    for t in ("0.40", "0.45", "0.50", "0.55", "0.60")
                ),
            ),
            Attribute(
                "width",
                "Roll width",
                tuple(_mm(w, "roll width", "幅寬", "roll width") for w in ("1125", "1128", "1295")),
            ),
            Attribute(
                "uv",
                "Ultraviolet behaviour",
                (
                    _v(
                        "PASS",
                        "ultraviolet transmitting",
                        "UV transmitting | high UV transmission | lets UV light through",
                        "紫外線可穿透 | 高透紫外 | 不擋紫外線",
                    ),
                    _v(
                        "CUT",
                        "ultraviolet blocking",
                        "UV blocking | UV cut-off type | absorbs UV light",
                        "紫外線截止 | 抗紫外截止型 | 會擋紫外線",
                    ),
                ),
            ),
        ),
    ),
    PartFamily(
        "AF",
        "aluminium frame",
        ("aluminium frame", "aluminum frame profile", "module frame bar"),
        ("鋁框", "鋁合金邊框", "模組邊框型材"),
        (
            Attribute(
                "side",
                "Frame side",
                (
                    _v(
                        "LONG",
                        "long side of the module",
                        "long side | longer edge | for the long edge",
                        "長邊 | 長框 | 用在長側",
                    ),
                    _v(
                        "SHORT",
                        "short side of the module",
                        "short side | shorter edge | for the short edge",
                        "短邊 | 短框 | 用在短側",
                    ),
                ),
            ),
            Attribute(
                "height",
                "Profile height",
                tuple(
                    _mm(h, "profile height", "高度", "profile height")
                    for h in ("30.0", "33.0", "35.0")
                ),
            ),
            Attribute(
                "length",
                "Cut length",
                tuple(
                    _mm(n, "cut length", "切割長度", "cut length")
                    for n in ("2382.0", "2278.0", "1762.0", "1134.0", "1303.0")
                ),
            ),
            Attribute(
                "temper",
                "Alloy and temper",
                (
                    _v(
                        "6063-T5",
                        "6063-T5",
                        "6063-T5 | 6063 T5 | T5 temper",
                        "6063-T5 | 6063 T5 | T5 狀態",
                    ),
                    _v(
                        "6063-T6",
                        "6063-T6",
                        "6063-T6 | 6063 T6 | T6 temper",
                        "6063-T6 | 6063 T6 | T6 狀態",
                    ),
                ),
            ),
            Attribute(
                "colour",
                "Surface colour",
                (
                    _v(
                        "SILVER",
                        "natural silver anodised",
                        "silver | natural anodised | uncoloured finish",
                        "銀色 | 原色陽極 | 本色",
                    ),
                    _v(
                        "BLACK",
                        "black anodised",
                        "black | black anodised | for all-black modules",
                        "黑色 | 黑色陽極 | 全黑模組用",
                    ),
                ),
            ),
        ),
    ),
    PartFamily(
        "CE",
        "TOPCon solar cell",
        ("TOPCon cell", "n-type TOPCon cell", "TOPCon solar wafer cell"),
        ("TOPCon 電池", "N 型 TOPCon 電池片", "TOPCon 太陽能電池"),
        (
            Attribute(
                "size",
                "Cell size",
                (
                    _v(
                        "182.2x210.0",
                        "182.2 mm x 210.0 mm",
                        "182.2x210 mm | 210 by 182.2 | rectangular 210R format",
                        "182.2x210 mm | 210*182.2 | 210R 矩形片",
                    ),
                    _v(
                        "182.2x183.8",
                        "182.2 mm x 183.8 mm",
                        "182.2x183.8 mm | 183.8 by 182.2 | 182 class with 183.8 mm length",
                        "182.2x183.8 mm | 183.8*182.2 | 182 尺寸、長 183.8",
                    ),
                    _v(
                        "210.0x210.0",
                        "210.0 mm x 210.0 mm",
                        "210x210 mm | 210 by 210 | full square G12 format",
                        "210x210 mm | 210*210 | G12 方片",
                    ),
                ),
            ),
            Attribute(
                "busbars",
                "Busbars",
                tuple(
                    _v(
                        f"{n}BB",
                        f"{n} busbars ({n}BB)",
                        f"{n}BB | {n} busbars | {n} main grid lines",
                        f"{n}BB | {n} 主柵 | {n} 條主柵線",
                    )
                    for n in (16, 18, 20)
                ),
            ),
            Attribute(
                "cut",
                "Delivery format",
                (
                    _v(
                        "FULL",
                        "full cell",
                        "full cell | uncut | delivered whole",
                        "整片 | 未切割 | 整片交貨",
                    ),
                    _v(
                        "HALF",
                        "laser-cut half cell",
                        "half cell | half-cut | cut into halves",
                        "半片 | 已切半 | 切成兩半",
                    ),
                ),
            ),
            Attribute(
                "thickness",
                "Nominal thickness",
                tuple(
                    _v(
                        t,
                        f"thickness {t} µm",
                        f"{t} µm thickness | {t} um thick | wafer of {t} microns",
                        f"厚度 {t} µm | {t} um 厚 | 厚度要 {t} 微米",
                    )
                    for t in ("130", "125", "110")
                ),
            ),
            Attribute(
                "bin",
                "Lowest efficiency bin",
                tuple(
                    _v(
                        e,
                        f"efficiency bin {e} % and above",
                        f"efficiency {e} % | at least {e} % efficient | {e} percent bin or better",
                        f"效率 {e} % | 效率至少 {e} % | {e}% 以上的效率檔",
                    )
                    for e in ("25.0", "25.4", "25.8")
                ),
            ),
        ),
    ),
    PartFamily(
        "JB",
        "junction box",
        ("junction box", "PV junction box", "module terminal box"),
        ("接線盒", "光電接線盒", "模組接線盒"),
        (
            Attribute(
                "design",
                "Design",
                (
                    _v(
                        "SPLIT3",
                        "split design with three boxes",
                        "split 3-box | three-piece split type | three separate boxes",
                        "分體三盒 | 三分體 | 分成三個盒子",
                    ),
                    _v(
                        "SINGLE",
                        "single-piece box",
                        "single box | one-piece type | all in one housing",
                        "單體盒 | 一體式 | 整合成一個盒子",
                    ),
                ),
            ),
            Attribute(
                "current",
                "Rated current",
                tuple(
                    _v(
                        i,
                        f"rated current {i} A",
                        f"rated {i} A | {i} amp rating | must carry {i} amperes",
                        f"額定 {i} A | {i} 安培 | 要能承受 {i} 安",
                    )
                    for i in ("25", "30", "35")
                ),
            ),
            Attribute(
                "cable",
                "Cable length",
                tuple(
                    _mm(n, "cable length", "線長", "cable length") for n in ("300", "350", "1200")
                ),
            ),
            Attribute(
                "connector",
                "Connector",
                (
                    _v(
                        "MC4",
                        "MC4 connector",
                        "MC4 connector | standard MC4 plugs | plain MC4, not EVO2",
                        "MC4 接頭 | 標準 MC4 | 一般 MC4、非 EVO2",
                    ),
                    _v(
                        "MC4-EVO2",
                        "MC4-EVO2 connector",
                        "MC4-EVO2 connector | EVO2 plugs | EVO2 generation connector",
                        "MC4-EVO2 接頭 | EVO2 插頭 | EVO2 款連接器",
                    ),
                ),
            ),
            Attribute(
                "potting",
                "Diode chamber",
                (
                    _v(
                        "POTTED",
                        "potted with silicone",
                        "potted | silicone-filled | filled with potting compound",
                        "灌膠 | 填充矽膠 | 內部灌封",
                    ),
                    _v(
                        "UNPOTTED",
                        "not potted, sealed by the lid",
                        "unpotted | lid-sealed, no filling | without potting compound",
                        "不灌膠 | 僅上蓋密封 | 內部不灌封",
                    ),
                ),
            ),
        ),
    ),
)

BY_PREFIX = {f.prefix: f for f in FAMILIES}


def _applicable(fam: PartFamily, attrs: dict[str, str]) -> list[Attribute]:
    return [
        a for a in fam.attributes if a.only_if is None or attrs.get(a.only_if[0]) == a.only_if[1]
    ]


def title_of(fam: PartFamily, attrs: dict[str, str]) -> str:
    parts = [fam.attribute(n).value(v).doc for n, v in attrs.items()]
    noun = fam.noun[0].upper() + fam.noun[1:]
    return f"{noun}, " + ", ".join(parts)


def build_parts(seed: int) -> list[Part]:
    """100 parts, no two with the same attributes, with the lifecycle of their revisions."""
    out: list[Part] = []
    for fam in FAMILIES:
        used: set[tuple[tuple[str, str], ...]] = set()
        base_no = 1000 + 7 * PREFIXES.index(fam.prefix)
        for g, split in enumerate(GROUP_SPLITS):
            rng = rng_for(seed, "part-group", fam.prefix, str(g))
            base_no += rng.randint(11, 60)
            while True:
                base: dict[str, str] = {}
                for a in fam.attributes:
                    if a.only_if is None or base.get(a.only_if[0]) == a.only_if[1]:
                        base[a.name] = rng.choice(a.values).value_id
                changes = []
                for a in _applicable(fam, base):
                    if any(b.only_if and b.only_if[0] == a.name for b in fam.attributes):
                        continue  # would change more than one attribute
                    changes += [
                        (a.name, v.value_id) for v in a.values if v.value_id != base[a.name]
                    ]
                picked = rng.sample(changes, 3)
                variants = [base, *({**base, n: v} for n, v in picked)]
                keys = [tuple(sorted(v.items())) for v in variants]
                if not used & set(keys):
                    used.update(keys)
                    break
            for k, attrs in enumerate(variants):
                out.append(
                    Part(
                        part_no=f"{fam.prefix}-{base_no}-{k + 1:02d}",
                        prefix=fam.prefix,
                        group=g,
                        split=split,
                        attributes=attrs,
                        title=title_of(fam, attrs),
                        differs_in=picked[k - 1][0] if k else None,
                    )
                )
    # Lifecycles: exact counts, spread over the splits. 200 revisions in total.
    order = sorted(out, key=lambda p: rng_for(seed, "lifecycle", p.part_no).random())
    plan = ["OBSOLETE"] * 5 + ["FUTURE"] * 6 + ["SINGLE"] * 12 + ["THREE"] * 12 + ["TWO"] * 65
    for p, life in zip(order, plan, strict=True):
        p.lifecycle = life
    return out
