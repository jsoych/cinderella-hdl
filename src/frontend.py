"""! @package cinderella.frontend
Compiler frontend containing the lexical analyzer, AST nodes, and
recursive-descent parser.
"""

from dataclasses import dataclass
from enum import Enum, auto


class FrontendError(SyntaxError):
    """! Base exception for lexical and syntax errors with caret diagnostics."""

    def __init__(self, message: str, source: str, position: int) -> None:
        self.source: str = source
        self.position: int = position
        pointer = " " * position + "^"
        super().__init__(f"{message} at index {position}:\n  {source}\n  {pointer}")


class LexerError(FrontendError):
    """! Raised when the lexer encounters invalid characters or escape sequences."""


class ParseError(FrontendError):
    """! Raised when the parser encounters unexpected tokens or malformed syntax."""


class TokenType(Enum):
    """! Enumeration of all valid token types in Cinderella expressions."""

    LITERAL = auto()  # Single character operand (e.g., 'a', 'b', '1')
    STAR = auto()     # Kleene star '*'
    PLUS = auto()     # Union/alternation '+'
    LPAREN = auto()   # Left parenthesis '('
    RPAREN = auto()   # Right parenthesis ')'
    EOF = auto()      # End of input


@dataclass(frozen=True)
class Token:
    """! Represents a single lexical token produced by the scanner."""

    kind: TokenType
    lexeme: str
    position: int


class RegexNode:
    """! Base class for all regular expression AST nodes."""


@dataclass(frozen=True)
class LiteralNode(RegexNode):
    """! AST node for a single literal character."""

    value: str


@dataclass(frozen=True)
class StarNode(RegexNode):
    """! AST node for a Kleene star repetition (e*)."""

    operand: RegexNode


@dataclass(frozen=True)
class ConcatNode(RegexNode):
    """! AST node for implicit concatenation of two expressions (ab)."""

    left: RegexNode
    right: RegexNode


@dataclass(frozen=True)
class UnionNode(RegexNode):
    """! AST node for alternation between two expressions (a + b)."""

    left: RegexNode
    right: RegexNode


class Lexer:
    """! Converts a raw expression string into a stream of typed tokens."""

    _SINGLE_CHAR_TOKENS: dict[str, TokenType] = {
        "*": TokenType.STAR,
        "+": TokenType.PLUS,
        "(": TokenType.LPAREN,
        ")": TokenType.RPAREN,
    }
    _ESCAPABLE_CHARS: set[str] = {"*", "+", "(", ")", "\\"}

    def __init__(self, source: str) -> None:
        """! Initializes the lexer with an input expression.

        @param source The raw expression string to tokenize.
        """
        self.source: str = source
        self._pos: int = 0

    def tokenize(self) -> list[Token]:
        """! Scans the entire source string and returns a list of tokens.

        @return A list of Token instances ending with TokenType.EOF.
        @exception LexerError If an invalid escape sequence or unexpected character is found.
        """
        tokens: list[Token] = []

        while self._pos < len(self.source):
            ch = self.source[self._pos]

            if ch.isspace():
                self._pos += 1
                continue

            if ch == "\\":
                tokens.append(self._scan_escape())
                continue

            if ch in self._SINGLE_CHAR_TOKENS:
                tokens.append(
                    Token(
                        kind=self._SINGLE_CHAR_TOKENS[ch],
                        lexeme=ch,
                        position=self._pos,
                    )
                )
                self._pos += 1
                continue

            if ch.isalnum():
                tokens.append(
                    Token(kind=TokenType.LITERAL, lexeme=ch, position=self._pos)
                )
                self._pos += 1
                continue

            raise LexerError(f"Unexpected character '{ch}'", self.source, self._pos)

        tokens.append(Token(kind=TokenType.EOF, lexeme="", position=self._pos))
        return tokens

    def _scan_escape(self) -> Token:
        """! Scans an escaped operator as a literal token.

        @return A Token with kind TokenType.LITERAL.
        @exception LexerError If the backslash is trailing or escapes an invalid character.
        """
        start = self._pos
        self._pos += 1

        if self._pos >= len(self.source):
            raise LexerError("Trailing backslash", self.source, start)

        escaped = self.source[self._pos]
        if escaped not in self._ESCAPABLE_CHARS:
            raise LexerError(
                f"Invalid escape sequence '\\{escaped}'", self.source, start
            )

        self._pos += 1
        return Token(kind=TokenType.LITERAL, lexeme=escaped, position=start)


class Parser:
    """! Parses a stream of tokens into an abstract syntax tree (AST)."""

    def __init__(self, tokens: list[Token], source: str) -> None:
        """! Initializes the parser with tokens and original source text.

        @param tokens List of tokens produced by Lexer.tokenize().
        @param source Original input string used for caret error reporting.
        """
        self._tokens: list[Token] = tokens
        self._source: str = source
        self._current: int = 0

    def parse(self) -> RegexNode:
        """! Parses the token stream and returns the root AST node.

        @return Root RegexNode representing the full expression.
        @exception ParseError If the input is empty or contains trailing/unmatched tokens.
        """
        if self._peek().kind == TokenType.EOF:
            raise ParseError("Empty expression", self._source, 0)

        node = self._parse_expr()

        if self._peek().kind != TokenType.EOF:
            tok = self._peek()
            raise ParseError(
                f"Unexpected token '{tok.lexeme}'", self._source, tok.position
            )

        return node

    def _parse_expr(self) -> RegexNode:
        """! Parses union expressions (concat '+' concat).

        @return A RegexNode representing union or lower-level expressions.
        """
        node = self._parse_concat()

        while self._peek().kind == TokenType.PLUS:
            plus_tok = self._advance()
            if self._peek().kind in (TokenType.EOF, TokenType.RPAREN, TokenType.PLUS):
                raise ParseError(
                    "Expected expression after '+'", self._source, plus_tok.position
                )
            right = self._parse_concat()
            node = UnionNode(left=node, right=right)

        return node

    def _parse_concat(self) -> RegexNode:
        """! Parses implicit concatenation of adjacent repeat expressions.

        @return A RegexNode representing concatenation or a single repeat node.
        """
        node = self._parse_repeat()

        while self._peek().kind in (TokenType.LITERAL, TokenType.LPAREN):
            right = self._parse_repeat()
            node = ConcatNode(left=node, right=right)

        return node

    def _parse_repeat(self) -> RegexNode:
        """! Parses postfix Kleene star operators (atom '*').

        @return A StarNode if '*' follows the atom, otherwise the atom itself.
        """
        node = self._parse_atom()

        while self._peek().kind == TokenType.STAR:
            self._advance()
            node = StarNode(operand=node)

        return node

    def _parse_atom(self) -> RegexNode:
        """! Parses atomic literals and parenthesized sub-expressions.

        @return A LiteralNode or grouped RegexNode.
        @exception ParseError If a parenthesis is unclosed or an invalid token appears.
        """
        tok = self._peek()

        if tok.kind == TokenType.LITERAL:
            self._advance()
            return LiteralNode(value=tok.lexeme)

        if tok.kind == TokenType.LPAREN:
            lparen = self._advance()
            if self._peek().kind == TokenType.RPAREN:
                raise ParseError(
                    "Empty parentheses '()'", self._source, lparen.position
                )
            node = self._parse_expr()
            if self._peek().kind != TokenType.RPAREN:
                raise ParseError(
                    "Unclosed '('", self._source, lparen.position
                )
            self._advance()
            return node

        raise ParseError(
            f"Unexpected token '{tok.lexeme or 'EOF'}'", self._source, tok.position
        )

    def _peek(self) -> Token:
        """! Returns the current lookahead token without consuming it.

        @return The current Token.
        """
        return self._tokens[self._current]

    def _advance(self) -> Token:
        """! Consumes and returns the current token.

        @return The consumed Token.
        """
        tok = self._tokens[self._current]
        if tok.kind != TokenType.EOF:
            self._current += 1
        return tok


def parse_expression(source: str) -> RegexNode:
    """! Convenience helper that lexes and parses a raw expression string into an AST.

    @param source The raw expression string to compile into an AST.
    @return The root RegexNode of the parsed expression.
    @exception FrontendError If lexical or syntax errors occur.
    """
    tokens = Lexer(source).tokenize()
    return Parser(tokens, source).parse()
