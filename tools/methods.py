"""The multiplication methods a routine can declare with ';! method:', with the text shown
in the README tables. Most link to a section of the README's 'The Algorithms' chapter."""

METHODS = {
    "shift and add":          "[shift&nbsp;and&nbsp;add](#1-binary-multiplication-shift-and-add)",
    "modified shift and add": "[modified shift&nbsp;and&nbsp;add](#2-modified-shift-and-add)",
    "tables of squares":      "[tables of squares](#3-tables-of-squares)",
    "logarithms":             "[log and exp tables](#4-logarithms)",
    "four bit multiply":      "[4 bit multiply](#5-four-bit-multiply)",
    "booth's algorithm":      "[Booth's algorithm](#6-booths-algorithm)",
    "hardware support":       "[hardware support](#7-hardware-support)",
    "repeated addition":      "[repeated addition](#8-repeated-addition)",
    "karatsuba":              "[shift&nbsp;and&nbsp;add](#1-binary-multiplication-shift-and-add) with "
                              "[Karatsuba](#9-karatsuba)",
}


def markdown(method):
    """README text for a method (or several, separated by ' + ')."""
    return " and ".join(METHODS[name] for name in method.split(" + ") if name)
