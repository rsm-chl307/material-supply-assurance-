"""Layout of the website's standard samples (split ``demo``; Owner request of 2026-12-23).

``CAT-TABLEFAQ``: a full product catalogue of 8 or 9 pages. Half of the guaranteed values of a
type are in a table, the other half in answers to customer questions; the other pages hold other
types, quality, packaging, use and ordering. The rules read the table; the answers are left to
the AI and to a person. It is written for a demonstration, after the reader was frozen and with
its limits in mind. It must not be used to measure the reader or the AI.
"""

from __future__ import annotations

from synthetic_data.spec_v3.ctq import Family
from synthetic_data.spec_v3.genres import DISCLAIMER, _cond, _fid, _unit_cell
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import (
    Builder,
    _cell,
    _grade_columns,
    _guar,
    _is_target,
    _listed,
    _supplier_ctx,
)
from synthetic_data.spec_v3.layouts_holdout4 import _mid
from synthetic_data.spec_v3.layouts_holdout5 import _name, _tidy
from synthetic_data.spec_v3.layouts_holdout7 import (
    _FAQ_ANSWERS,
    _FAQ_GENERAL,
    _FAQ_MATERIAL_QUESTIONS,
    _FAQ_QUESTIONS,
)
from synthetic_data.spec_v3.phrasing import display_unit
from synthetic_data.spec_v3.world import Supplier, World

SPLIT = "demo"
# Text of the catalogue pages. It names no value of a characteristic that is checked.
_ABOUT = (
    "{s} makes {goods} for manufacturers of photovoltaic modules. We develop, produce and test "
    "our products in one plant, so that every question reaches the people who can answer it.",
    "This catalogue helps you to choose a type, to order it and to use it in your production. It "
    "is written for buyers, for quality engineers and for the people who work with the goods.",
    "The guaranteed values apply to every delivery. We only change them in a new issue of this "
    "catalogue, and we inform our customers before a new issue comes into force.",
    "Pictures, colours and descriptions show typical goods. They are not part of the guarantee.",
)
_CONTENTS = (
    "Our product range",
    "Data of the types",
    "Quality assurance",
    "Packaging, transport and storage",
    "Use in your production",
    "Ordering and service",
)
_CHOICE = (
    "All types are made on the same lines and from the same raw materials. They differ in the "
    "values that we guarantee. Please choose the type before you order, because goods of "
    "different types must not be mixed in one module.",
    "If you change from one type to another, make a trial run with your own process first. Our "
    "service team can take part and helps you to judge the result.",
    "The type is printed on the label of every packing unit. The data of one type do not apply to "
    "any other type, even if the names are similar.",
)
_QUALITY = (
    ("Raw materials", "We buy raw materials only from suppliers that we have approved. Every "
     "delivery is compared with its certificate and is released before it goes to production."),
    ("During production", "The operators check the first piece after every change of type and "
     "repeat the check at fixed intervals. The results are stored together with the lot number."),
    ("Final inspection", "The laboratory takes samples from every lot. A lot is only packed when "
     "all results are inside the guaranteed values. Lots that fail are blocked and are never "
     "delivered under the same type name."),
    ("Long-term tests", "Once a year an independent laboratory repeats the ageing tests on current "
     "goods. We send you the latest report if you ask for it."),
    ("Traceability", "With the lot number we can find the raw materials, the machine settings and "
     "the test results of your delivery. Please keep the label until the goods have been used."),
    ("Certificates", "On request, a certificate with the measured results of the lot comes with "
     "the delivery. Please ask for it in your order."),
    ("Changes", "We inform you in writing before we change the raw materials, the process or the "
     "place of production, and we send samples for your own approval."),
)  # fmt: skip
_PACKING = (
    ("Packaging", "The goods are packed on wooden pallets with edge protection and are wrapped in "
     "film. The wood is treated for export. Packaging for sea transport also has a cover and "
     "drying agent inside."),
    ("Labels", "Every pallet has a label on two sides with the type, the quantity, the lot number "
     "and the date of production. The bar code holds the same data."),
    ("Loading", "Lift the pallets from below and only one at a time. Secure them in the vehicle "
     "against sliding. Do not put other goods on top."),
    ("On arrival", "Check the packaging before you sign the delivery note. Write visible damage on "
     "the note, take pictures and tell us within 3 working days."),
    ("Storage", "Store the goods indoors in the closed packaging. Keep them away from rain, "
     "direct sunlight, dust and chemicals. Use the oldest lot first."),
    ("Opened packages", "Close an opened package again after every shift. Use its content within "
     "14 days."),
    ("Return of packaging", "Pallets and covers can be used again. Our drivers take them back "
     "with the next delivery if you tell us the number in advance."),
)  # fmt: skip
_SERVICE = (
    ("Your order", "Please name the type, the quantity, the place of delivery and the date. We "
     "confirm every order in writing. The confirmation is binding for both sides."),
    ("Samples", "Samples come from normal production and carry the same label as later "
     "deliveries. Please tell us what you want to test, so that we can send enough pieces."),
    ("Complaints", "Send us the lot number, a description and pictures. Keep the goods until we "
     "have answered. We send you a first answer within 3 working days and a written report when "
     "the cause is known."),
    ("Training", "We show your team how to unpack, check and use the goods. The training takes "
     "place in your plant or online."),
    ("Environment", "Offcuts and used packaging can be recycled. Ask our service team for the "
     "address of a recycling company near you."),
)  # fmt: skip
_GOODS = {
    "SOLAR_GLASS": "solar glass",
    "ENCAPSULANT_FILM": "encapsulant film",
    "ALUMINUM_FRAME": "aluminium frames",
    "TOPCON_CELL": "solar cells",
    "JUNCTION_BOX": "junction boxes",
}
_USE = {
    "SOLAR_GLASS": (
        "Wear clean gloves and touch the sheets only at the edges. Fingerprints on the coated side "
        "are difficult to remove.",
        "Put the sheets on the line with suction cups. The cups must be clean and must not leave "
        "marks on the coating.",
        "Clean the sheets with deionised water and soft brushes. Do not use powder, solvents or "
        "cleaning agents that contain fluoride.",
        "The coated side faces the sun. It is marked on the label and can be found with a simple "
        "light test that we show you.",
        "Never cut, drill or grind the sheets. They have been heat treated and would break.",
    ),
    "ENCAPSULANT_FILM": (
        "Let the closed rolls reach the temperature of the production hall before you open them. "
        "Otherwise water from the air can settle on the film.",
        "Unroll the film without tension. A film that has been pulled shrinks more during "
        "lamination and can move the cells.",
        "Cut the film with a sharp blade and remove dust from the table before every sheet.",
        "Set the laminator with a trial module. Pressure, time and temperature depend on your "
        "machine; our service team suggests a starting point.",
        "Do not touch the film with bare hands and do not write on it.",
    ),
    "ALUMINUM_FRAME": (
        "Keep the protective film on the profiles until the module is finished. It protects the "
        "surface against scratches.",
        "Put the profiles down on wood or felt, never on concrete or steel.",
        "Fill the groove with sealant without gaps and press the corners together in one step. "
        "Remove sealant that comes out before it is dry.",
        "Use only corner keys that belong to the profile. Other keys can open the corners later.",
        "Clean the surface with water and a soft cloth. Do not use acids or alkaline cleaners.",
    ),
    "TOPCON_CELL": (
        "Open the boxes only in a clean room and wear gloves without powder. The cells are thin "
        "and break easily.",
        "Lift the cells with suction cups of soft material. Do not slide one cell over another.",
        "Set the soldering station with cells of the same type. Too much heat damages the contacts "
        "and can cause cracks.",
        "Use cells of one box for one module, so that all cells in it behave in the same way.",
        "Inspect the finished strings with a camera before lamination. A broken cell can still be "
        "replaced at this point.",
    ),
    "JUNCTION_BOX": (
        "Clean the back of the module before you attach the boxes. Dust and grease weaken the "
        "adhesive.",
        "Press every box down evenly and do not move it until the adhesive has set.",
        "Solder or weld the ribbons without pulling them. Check every joint before you fill the "
        "box with potting material.",
        "Close the connectors by hand until you hear a click. Never open a connector under load.",
        "Lead the cables in a wide curve and fix them to the frame, so that they do not rub on "
        "the back of the module.",
    ),
}


def cat_tablefaq(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Every other characteristic is in the table, the rest in the answers; none is in both."""
    assert sup is not None
    ctx, product = _supplier_ctx(  # always "clean": no simulated typing errors in a demonstration
        world, fam, sup, idx, "clean", genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} {{grade}}",
        number=f"PC-{sup.supplier_id}-{idx + 1}", revision=f"{idx + 1}", days=-30, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng

    def page(title: str, texts: list[str]) -> None:
        doc.add(Block("pagebreak"))
        doc.add(Block("heading", title, level=1))
        for text in texts:
            doc.add(Block("para", text))

    def page_of(title: str, parts: tuple[tuple[str, str], ...]) -> None:
        page(title, [])
        for head, text in parts:
            doc.add(Block("heading", head, level=2))
            doc.add(Block("para", text))

    listed = _listed(ctx, fam, product, 0.1)
    grades = _grade_columns(world, sup, product, 2, "C")
    others = [c for c in grades if not _is_target(c, product)]
    doc.add(Block("heading", f"{fam.label}: product catalogue", level=1))
    doc.add(Block("para", f"{sup.name}\nCatalogue {doc.doc_number}, issue {doc.revision}"))
    doc.add(Block("heading", "About us and about this catalogue", level=2))
    for text in _ABOUT:
        doc.add(Block("para", text.format(s=sup.name, goods=_GOODS[fam.code])))
    doc.add(Block("heading", "Contents", level=2))
    for k, title in enumerate(_CONTENTS, 1):
        doc.add(Block("para", f"{k}. {title}"))

    page("Our product range", [f"We make {_GOODS[fam.code]} in {len(grades)} types."])
    names = [[g, fam.variants[p.variant] if p else fam.variants[product.variant]]
             for g, p, _ in grades]  # fmt: skip
    doc.add(Block("table", rows=[["Type", "Description"], *names], header_rows=1))
    doc.add(Block("heading", "How to choose a type", level=2))
    for text in _CHOICE:
        doc.add(Block("para", text))

    intro = (
        f"The table shows the values of {product.grade} that most customers ask for. Further "
        "guaranteed values are given in the answers to customer questions below."
    )
    page(f"{fam.label} {product.grade}", [intro])
    doc.add(Block("heading", "Guaranteed values", level=2))
    rows = [["Characteristic", "Value", "Unit", "Condition"]]
    row_facts: dict[int, list[str]] = {}
    for c in listed[::2]:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, tags, unit_in_text=False)
        row_facts[len(rows)] = [_fid(ctx, c)]
        rows.append([label, w.text, _unit_cell(w, c, False), _cond(c) or "-"])
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.add(Block("heading", f"Questions about {product.grade}", level=2))
    general = rng.sample(_FAQ_GENERAL, 4)
    asked: list[tuple[str, str, list[str]]] = []
    for c in listed[1::2]:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "QUESTION_ANSWER"])
        pool = _FAQ_QUESTIONS if c.kind == "NUMERIC" else _FAQ_MATERIAL_QUESTIONS
        cond = f" ({_cond(c)})" if c.context else ""
        asked.append(
            (
                rng.choice(pool).format(n=_mid(label), g=product.grade),
                rng.choice(_FAQ_ANSWERS).format(v=w.text, c=cond),
                [_fid(ctx, c)],
            )
        )
    for k, (question, answer, facts) in enumerate(asked, 1):
        doc.add(Block("para", f"Q{k}: {question}"))
        doc.add(Block("para", _tidy(f"A{k}: {answer}"), facts=facts))

    for col in others[: 1 + idx % 2]:
        page(f"{fam.label} {col[0]}", [f"The values on this page apply to {col[0]} only."])
        rows = [["Characteristic", "Value", "Unit", "Condition"]]
        for c in listed:
            text, written = _cell(ctx, c, col)
            if text != "-":
                unit = _unit_cell(written, c, False) if written else display_unit(c.unit) or "-"
                rows.append([c.name, text, unit, _cond(c) or "-"])
        doc.add(Block("heading", "Guaranteed values", level=2))
        doc.add(Block("table", rows=rows, header_rows=1))

    page_of("Quality assurance", _QUALITY)
    page_of("Packaging, transport and storage", _PACKING)
    page("Use in your production", list(_USE[fam.code]))
    page_of("Ordering and service", _SERVICE)
    doc.add(Block("heading", "Questions about ordering", level=2))
    for question, answer in general:
        doc.add(Block("para", question))
        doc.add(Block("para", answer.format(a=rng.choice((2, 3, 4)), b=rng.choice((4, 6)))))
    doc.doc_nuisances.extend(["QUESTION_ANSWER", "DISTRACTOR_PRODUCTS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


LAYOUTS_DEMO: dict[str, dict[str, Builder]] = {"SUPPLIER_CATALOGUE": {"CAT-TABLEFAQ": cat_tablefaq}}
DEMO_LAYOUTS = frozenset(LAYOUTS_DEMO["SUPPLIER_CATALOGUE"])
