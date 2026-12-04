"""Chemistry assistant prototype. PubChem lookup is not implemented yet.

Assumes a complete, balanced reaction that goes to completion. The equation
is a display label: calculations use the separately entered coefficients.
ChemPy parses formulas and supplies average molar masses. Online compound
verification and automatic equation checking are future improvements.
"""

from dataclasses import dataclass
from math import isfinite
from drafter import *
from chempy import Substance


@dataclass
class Reactant:
    """One reactant, with starting mass in g and molar mass in g/mol."""
    formula: str
    coefficient: int
    mass: float
    molar_mass: float


@dataclass
class State:
    """Information saved across the five pages."""
    equation: str
    reactants: list[Reactant]
    product_formula: str
    product_coefficient: int
    actual_yield: float
    reaction_enthalpy: float
    message: str


def new_state() -> State:
    """Create a fresh state without sharing a mutable reactant list."""
    return State("", [], "", 1, 0.0, 0.0, "")


def number(text: str) -> float:
    """Convert text to a finite number, rejecting nan and infinity.

    try/except catches conversion errors so bad input shows a helpful message
    instead of crashing the website. ValueError signals invalid input.
    """
    value = float(text)
    if not isfinite(value):
        raise ValueError("Enter a finite number.")
    return value


def molar_mass(formula: str) -> float:
    """Use ChemPy's formula parser instead of a custom atomic-mass table."""
    value = float(Substance.from_formula(formula).mass)
    if not isfinite(value) or value <= 0:
        raise ValueError("Formula must have a positive molar mass.")
    return value


def reaction_extent(reactants: list[Reactant]) -> float:
    """Find the smallest moles/coefficient: mol of reaction as written."""
    extent = reactants[0].mass / reactants[0].molar_mass / reactants[0].coefficient
    for reactant in reactants:
        possible = reactant.mass / reactant.molar_mass / reactant.coefficient
        if possible < extent:
            extent = possible
    return extent


def make_page(state: State, content: list) -> Page:
    """Put text on separate lines using Drafter Paragraph components.

    isinstance checks whether an item is plain text; existing components such
    as inputs, headings, and buttons are preserved. CSS classes below select
    only our app's text, headings, and messages, leaving Drafter's tools alone.
    """
    formatted = []
    for item in content:
        if isinstance(item, str):
            formatted.append(Paragraph(item, classes="chem-text"))
        else:
            formatted.append(item)
    return Page(state, formatted)


def page_title(text: str) -> Header:
    """Use a consistent blue heading on each page."""
    return Header(text, classes="chem-title")


def notice(text: str) -> Paragraph:
    """Highlight feedback without relying on color alone."""
    return Paragraph(text, classes="chem-notice" if text else "chem-empty")


@route
def index(state: State) -> Page:
    """Show the home page; Drafter uses index as its starting route."""
    return make_page(state, [
        page_title("Chemistry Assistant"),
        "Calculate limiting reactants, yields, leftover masses, and heat.",
        "Use a balanced equation. Enter every reactant separately.",
        "Prototype: assumes complete reaction; no PubChem verification yet.",
        Button("Start", reaction_setup)
    ])


@route
def reaction_setup(state: State) -> Page:
    """Show inputs for the equation and selected product."""
    return make_page(state, [
        page_title("Step 1: Reaction Setup"),
        notice(state.message),
        Paragraph("Balanced equation (display label, e.g. 2 H2 + O2 -> 2 H2O):"),
        TextBox("equation", state.equation),
        LineBreak(),
        "Example: in 2 H2 + O2 -> 2 H2O, the product formula is H2O and its coefficient is 2.",
        "Product formula: the chemical symbols and subscripts, such as H2O. Omit phase labels.",
        TextBox("product_formula", state.product_formula),
        LineBreak(),
        "Product coefficient: the whole number BEFORE the product formula (2 for 2 H2O; 1 if absent).",
        TextBox("product_coefficient", str(state.product_coefficient)),
        LineBreak(),
        Button("Save and Continue", save_reaction), Button("Home", index)
    ])


@route
def save_reaction(state: State, equation: str, product_formula: str,
                  product_coefficient: str) -> Page:
    """Validate and save reaction details, then show reactants."""
    try:
        coefficient = number(product_coefficient)
        if not equation.strip() or coefficient <= 0 or coefficient != int(coefficient):
            raise ValueError("Enter an equation and a positive whole-number coefficient.")
        molar_mass(product_formula.strip())
    except Exception:
        # ChemPy can raise several parser exceptions; this boundary translates
        # them into a user message. No state is changed until validation passes.
        state.message = "Check your equation, product formula, and whole-number coefficient."
        return reaction_setup(state)
    state.equation = equation.strip()
    state.product_formula = product_formula.strip()
    state.product_coefficient = int(coefficient)
    state.message = ""
    return reactant_entry(state)


@route
def reactant_entry(state: State) -> Page:
    """Show the reactant form and a removal button for each saved reactant."""
    content = [page_title("Step 2: Reactants"), state.equation, notice(state.message),
               "Add EVERY reactant separately, then click Next after all are listed.",
               "For 2 H2 + O2 -> 2 H2O: enter H2 with coefficient 2, and O2 with coefficient 1.",
               "Formula (omit phase labels):", TextBox("formula", ""),
               "Coefficient (number before this reactant; use 1 if absent):", TextBox("coefficient", "1"),
               "Starting mass in grams (not moles):", TextBox("mass", ""),
               Button("Add Reactant", add_reactant)]
    for position in range(len(state.reactants)):
        reactant = state.reactants[position]
        content.append(f"{reactant.formula}: {reactant.mass:g} g; coefficient {reactant.coefficient}")
        content.append(Button("Remove " + reactant.formula, remove_reactant,
                              Argument("position", position)))
    content.append(Button("Next", experiment_details))
    content.append(Button("Back to Setup", reaction_setup))
    return make_page(state, content)


@route
def add_reactant(state: State, formula: str, coefficient: str, mass: str) -> Page:
    """Add a validated Reactant instance to State's list."""
    try:
        amount = number(mass)
        count = number(coefficient)
        formula = formula.strip()
        if amount < 0 or count <= 0 or count != int(count):
            raise ValueError("Mass must be nonnegative; coefficient must be a positive integer.")
        weight = molar_mass(formula)
        for reactant in state.reactants:
            if reactant.formula == formula:
                raise ValueError("Remove the existing entry before adding that formula again.")
    except Exception:
        state.message = "Check formula, mass (0 or greater), coefficient, and duplicate entries."
        return reactant_entry(state)
    state.reactants.append(Reactant(formula, int(count), amount, weight))
    state.message = "Reactant added."
    return reactant_entry(state)


@route
def remove_reactant(state: State, position: int) -> Page:
    """Remove a saved reactant by its list position."""
    if 0 <= position < len(state.reactants):
        state.reactants.pop(position)
        state.message = "Reactant removed."
    else:
        state.message = "That reactant no longer exists."
    return reactant_entry(state)


@route
def experiment_details(state: State) -> Page:
    """Show yield and heat inputs, requiring at least one reactant."""
    if not state.reactants:
        state.message = "Add at least one reactant before continuing."
        return reactant_entry(state)
    return make_page(state, [
        page_title("Step 3: Experiment Details"), notice(state.message),
        "Actual collected mass of the selected product (g):",
        TextBox("actual_yield", str(state.actual_yield)),
        "Reaction enthalpy (kJ for ONE reaction as the balanced equation is written):",
        TextBox("reaction_enthalpy", str(state.reaction_enthalpy)),
        "Use negative for released heat and positive for absorbed heat.",
        "Example: for 2 H2 + O2 -> 2 H2O, enter -571.6 kJ when forming liquid water.",
        "Use an enthalpy matching your equation and physical states; enter 0 if heat is unknown.",
        Button("Calculate", calculate), Button("Back", reactant_entry)
    ])


@route
def calculate(state: State, actual_yield: str, reaction_enthalpy: str) -> Page:
    """Save finite experimental values and show results."""
    try:
        actual = number(actual_yield)
        enthalpy = number(reaction_enthalpy)
        if actual < 0:
            raise ValueError("Actual yield cannot be negative.")
    except ValueError:
        state.message = "Enter a nonnegative actual yield and a finite enthalpy."
        return experiment_details(state)
    state.actual_yield = actual
    state.reaction_enthalpy = enthalpy
    state.message = ""
    return results(state)


@route
def results(state: State) -> Page:
    """Calculate yields, tied limiting reactants, leftovers, and heat."""
    if not state.reactants or not state.product_formula:
        state.message = "Complete setup and add reactants first."
        return reaction_setup(state)
    extent = reaction_extent(state.reactants)
    product_moles = extent * state.product_coefficient
    theoretical = product_moles * molar_mass(state.product_formula)
    content = [page_title("Step 4: Results"), state.equation,
               "Assumes your entered coefficients form a complete balanced reaction.",
               f"Theoretical yield of {state.product_formula}: {theoretical:.4f} g"]
    if theoretical > 0:
        percent = state.actual_yield / theoretical * 100
        content.append(f"Percent yield: {percent:.2f}%")
        if percent > 100:
            content.append("Yield exceeds 100%; check measurements, purity, and inputs.")
    else:
        content.append("Percent yield undefined: theoretical yield is zero.")
    for reactant in state.reactants:
        possible = reactant.mass / reactant.molar_mass / reactant.coefficient
        if abs(possible - extent) <= 1e-9 * max(1.0, abs(extent)):
            content.append("Limiting reactant (ties possible): " + reactant.formula)
        remaining = max(0.0, reactant.mass - extent * reactant.coefficient * reactant.molar_mass)
        content.append(f"{reactant.formula} remaining: {remaining:.4f} g")
    if state.reaction_enthalpy < 0:
        content.append("Reaction type: exothermic")
    elif state.reaction_enthalpy > 0:
        content.append("Reaction type: endothermic")
    else:
        content.append("Entered enthalpy is zero: heat is not specified or the net change is zero.")
    heat_per_mole = state.reaction_enthalpy / state.product_coefficient
    content.append(f"Heat per mole of selected product: {heat_per_mole:.4f} kJ/mol")
    content.append(f"Theoretical heat for these starting amounts: {extent * state.reaction_enthalpy:.4f} kJ")
    content.append(Button("Edit Reactants", reactant_entry))
    content.append(Button("Edit Experiment", experiment_details))
    content.append(Button("Start Over", reset))
    return make_page(state, content)


@route
def reset(state: State) -> Page:
    """Start again with a fresh state and empty reactant list."""
    return index(new_state())


def run_tests() -> None:
    """Test every route plus invalid input, zero yield, ties, and chemistry."""
    from bakery import assert_equal
    assert_equal(index(new_state()).content[0], page_title("Chemistry Assistant"))
    assert_equal(reaction_setup(new_state()).content[0], page_title("Step 1: Reaction Setup"))
    state = new_state()
    save_reaction(state, "2 H2 + O2 -> 2 H2O", "H2O", "2")
    assert_equal(state.product_coefficient, 2)
    assert_equal(reactant_entry(state).content[0], page_title("Step 2: Reactants"))
    add_reactant(state, "H2", "2", "4.032")
    add_reactant(state, "O2", "1", "63.996")
    assert_equal(len(state.reactants), 2)
    assert_equal(round(reaction_extent(state.reactants), 6), 1.0)
    assert_equal(experiment_details(state).content[0], page_title("Step 3: Experiment Details"))
    calculate(state, "30", "-571.6")
    assert_equal(state.actual_yield, 30.0)
    assert_equal(state.reaction_enthalpy, -571.6)
    assert_equal(Paragraph("Theoretical yield of H2O: 36.0300 g", classes="chem-text") in results(state).content, True)
    assert_equal(Paragraph("Percent yield: 83.26%", classes="chem-text") in results(state).content, True)
    assert_equal(Paragraph("Reaction type: exothermic", classes="chem-text") in results(state).content, True)
    assert_equal(
        Paragraph("Heat per mole of selected product: -285.8000 kJ/mol", classes="chem-text")
        in results(state).content, True)
    add_reactant(state, "N2", "1", "-1")
    assert_equal(len(state.reactants), 2)
    remove_reactant(state, 1)
    assert_equal(len(state.reactants), 1)
    assert_equal(reset(state).state.reactants, [])
    assert_equal(results(new_state()).content[0], page_title("Step 1: Reaction Setup"))
    assert_equal(experiment_details(new_state()).content[0], page_title("Step 2: Reactants"))
    save_reaction(state, "bad", "???", "0")
    assert_equal(state.product_formula, "H2O")
    calculate(state, "-1", "0")
    assert_equal(state.actual_yield, 30.0)
    state.reactants[0].mass = 0
    assert_equal(
        Paragraph("Percent yield undefined: theoretical yield is zero.", classes="chem-text")
        in results(state).content, True)


# CSS controls appearance: class selectors target our own components. The
# empty-message class hides unused notices; it does not hide validation text.
# Embedded CSS keeps deployment self-contained without a separate asset file.
add_website_css("""
.chem-title {
    color: #174e78;
    border-bottom: 3px solid #249b92;
    padding: 12px 0;
    margin: 12px 0 20px;
}
.chem-text { color: #203549; line-height: 1.6; margin: 12px 0; }
.chem-notice {
    color: #174e78;
    background: #eaf5fc;
    border-left: 4px solid #249b92;
    padding: 12px 16px;
    margin: 16px 0;
    font-weight: bold;
}
.chem-empty { display: none; }
""")

set_website_title("Chemistry Assistant")
set_site_information(
    author="Gerson Sotelo-Gabriel",
    description="A student chemistry assistant for stoichiometry and reaction heat.",
    sources=["https://drafter-edu.github.io/drafter/", "https://pythonhosted.org/chempy/",
             "Developed with ChatGPT assistance; upload the complete conversation."],
    planning=[],
    links=[],
)

if __name__ == "__main__":
    run_tests()
    start_server(new_state())
