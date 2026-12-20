"""Pure IRC protocol layer: no networking, no UI."""
from .message import Message, Prefix, ProtocolError, build, decode_line, split_text_for_line
from .isupport import ISupport, casefold, parse_modes

__all__ = ["Message", "Prefix", "ProtocolError", "build", "decode_line", "split_text_for_line",
           "ISupport", "casefold", "parse_modes"]
