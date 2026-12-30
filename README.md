# cinderella-hdl

A regular-expression-to-Verilog compiler grounded in formal automata theory (Hopcroft and Ullman). Translates regexes into both a reference one-hot NFA (Thompson’s construction) and a Hopcroft-minimized DFA, then generates formal miter circuits to prove cycle-accurate hardware equivalence.

Named in tribute to John Hopcroft and Jeffrey Ullman’s 1979 classic, *Introduction to Automata Theory, Languages, and Computation* ("The Cinderella Book").

---

## Architecture & Formal Pipeline

`cinderella-hdl` treats hardware synthesis as a sequence of structure-preserving transformations from formal language theory to synthesizable Verilog-2001 RTL:

```text
  Regex String: "(a + b)* c"
        │
        ▼
┌───────────────────────────────┐
│ 1. Lexer & Stratified Parser  │  Deterministic LL(1) / DPDA over stratified BNF
└───────────────┬───────────────┘
                │  AST (Union, Concat, Star, Literal)
                ▼
┌───────────────────────────────┐
│ 2. AlphabetCodec (Σ / ~)      │  Partitions alphabet into equivalence classes
└───────┬───────────────┬───────┘  & emits encoding_map.txt + regex_pkg.vh
        │               │
        ▼               ▼
┌──────────────┐ ┌──────────────┐
│ Thompson NFA │ │ Hopcroft DFA │  Subset Construction + O(n log n) Partition Refinement
└──────┬───────┘ └──────┬───────┘
       │                │
       ▼                ▼
┌──────────────┐ ┌──────────────┐
│ regex_nfa.v  │ │ regex_dfa.v  │  Synthesizable Pure Verilog-2001 RTL
└──────┬───────┘ └──────┬───────┘
       │                │
       └───────┬────────┘
               ▼
┌───────────────────────────────┐
│ 3. Formal Miter Verification  │  miter_verify.v (XOR equivalence + SymbiYosys)
└───────────────────────────────┘
```

### Key Mathematical Components
1. **Stratified Deterministic Grammar:** Resolves operator precedence (`*` > concatenation > `+`) and associativity structurally via layered BNF rules (`<union>` → `<concatenation>` → `<quantified>` → `<atom>`), guaranteeing unique AST derivations.
2. **Equivalence-Class Alphabet Compression (`AlphabetCodec`):** Partitions the input alphabet Σ by behavioral equivalence with respect to the AST, compressing wide character buses into dense \(\lceil \log_2 k \rceil\)-bit symbol IDs while reserving ID `0` for `<OTHER>`.
3. **Dual RTL Synthesis:**
   * **Reference Model (`regex_nfa.v`):** Eliminates ε-transitions algebraically via ε-closure and maps NFA states directly to one-hot flip-flops.
   * **Optimized DUT (`regex_dfa.v`):** Applies powerset construction followed by Hopcroft’s partition refinement to emit a minimal binary-encoded FSM.
4. **Formal Equivalence Checking (`miter_verify.v`):** Instantiates both circuits side-by-side under shared symbolic inputs and verifies cycle-accurate bisimulation (\(L_{\text{NFA}} \oplus L_{\text{DFA}} = \emptyset\)) via `XOR` comparison and SAT/SMT model checking (SymbiYosys).

---

## Grammar Specification

Unescaped whitespace is stripped during lexical scanning; metacharacters (`+`, `*`, `(`, `)`, `\`, and literal spaces) can be escaped with `\`.

```bnf
<regex>         ::= <union>

<union>         ::= <union> "+" <concatenation>
                  | <concatenation>

<concatenation> ::= <concatenation> <quantified>
                  | <quantified>

<quantified>    ::= <quantified> "*"
                  | <atom>

<atom>          ::= <literal>
                  | "(" <regex> ")"
```

---

## Repository Structure

```text
cinderella-hdl/
├── src/
│   ├── __init__.py
│   ├── frontend.py      # Lexer, Stratified Parser, and AlphabetCodec
│   ├── nfa.py           # Thompson's construction & algebraic ε-closure
│   ├── dfa.py           # Subset construction, Hopcroft minimization & equivalence proof
│   └── verilog.py       # Pure Verilog-2001 & Miter RTL code generator [Next]
├── tests/
├── examples/
├── environment.yml
├── .gitignore
└── README.md
```

---

## Quick Start (Frontend Prototype)

Requires **Python 3.11+**.

```bash
python -m cinderellahdl.frontend
```

Example output for `(a + b)* c`:
```text
# Alphabet Encoding Manifest (bit_width = 2)
# Total Equivalence Classes: 4
SYM_ID | BINARY | ASCII_HEX | LABEL
-------+--------+-----------+------
0      | 00     | DEFAULT   | <OTHER>
1      | 01     | 0x61      | 'a'
2      | 10     | 0x62      | 'b'
3      | 11     | 0x63      | 'c'
```

---

## Verification Toolchain

Generated RTL targets pure **Verilog-2001** for broad compatibility with open-source EDA tools:
* **Simulation & Linting:** [Verilator](https://veripool.org) / [Icarus Verilog](https://github.com)
* **Formal Model Checking:** [Yosys](https://github.com) & [SymbiYosys](https://github.com) (available via the [OSS CAD Suite](https://github.com))

---

## References
* J. E. Hopcroft and J. D. Ullman, *Introduction to Automata Theory, Languages, and Computation*, Addison-Wesley, 1979.
* C. Baier and J.-P. Katoen, *Principles of Model Checking*, MIT Press, 2008.
