"""
Token Estimator - Token counter

Use tiktoken Make precise counts and fall back to heuristic estimates when not available.
"""

import logging
from functools import lru_cache
from typing import Optional

logger = logging.getLogger(__name__)

# tiktoken Encoder cache
_encoders: dict = {}
_tiktoken_available: bool | None = None  # None=Not detected, True=Available, False=Not available
_logged_method: bool = False  # Whether the usage plan log has been output


def _check_tiktoken_availability(log_result: bool = False) -> bool:
    """
    Detection tiktoken Is it available

    Args:
        log_result: Whether to output logs (output when actually used for the first time)
    """
    global _tiktoken_available, _logged_method

    if _tiktoken_available is not None:
        # Detected, only log output when needed for the first time
        if log_result and not _logged_method:
            _logged_method = True
            if _tiktoken_available:
                logger.info(" Token counting scheme: tiktoken Accurate counting")
            else:
                logger.warning(" Token counting scheme: heuristic estimation")
        return _tiktoken_available

    try:
        import tiktoken
        tiktoken.get_encoding("cl100k_base")
        _tiktoken_available = True
        if log_result:
            _logged_method = True
            logger.info(" Token counting scheme: tiktoken Accurate counting")
    except ImportError:
        _tiktoken_available = False
        if log_result:
            _logged_method = True
            logger.warning(" Token counting scheme: heuristic estimation (tiktoken Not installed)")
    except Exception as e:
        _tiktoken_available = False
        if log_result:
            _logged_method = True
            logger.warning(f" Token counting scheme: heuristic estimation (tiktoken Initialization failed: {e})")

    return _tiktoken_available


# Silent detection when module is loaded (no log output)
_check_tiktoken_availability(log_result=False)


def _get_tiktoken_encoder(model: str):
    """
    get tiktoken Encoder (with cache)

    Args:
        model: Model name

    Returns:
        tiktoken encoder or None
    """
    if model in _encoders:
        return _encoders[model]

    try:
        import tiktoken

        # Try to get the encoder by model name
        try:
            encoder = tiktoken.encoding_for_model(model)
        except KeyError:
            # Unknown model, use cl100k_base(GPT-4/3.5 encoding used)
            encoder = tiktoken.get_encoding("cl100k_base")

        _encoders[model] = encoder
        return encoder
    except ImportError:
        logger.debug("tiktoken not available, using heuristic estimation")
        _encoders[model] = None
        return None
    except Exception as e:
        logger.warning(f"Failed to get tiktoken encoder: {e}")
        _encoders[model] = None
        return None


class TokenEstimator:
    """Token estimator"""

    @staticmethod
    def count_tokens(text: str, model: str = "gpt-4") -> int:
        """
        Calculated text token Quantity

        priority use tiktoken Precise counting, using heuristic estimates when not available.

        Args:
            text: text to count
            model: Model name (used to select the correct encoder)

        Returns:
            Token Quantity
        """
        if not text:
            return 0

        # Output usage plan log when first called
        _check_tiktoken_availability(log_result=True)

        # Try using tiktoken
        encoder = _get_tiktoken_encoder(model)
        if encoder is not None:
            try:
                return len(encoder.encode(text))
            except Exception as e:
                logger.debug(f"tiktoken encode failed: {e}, falling back to heuristic")

        # heuristic estimation
        return TokenEstimator._heuristic_estimate(text)

    @staticmethod
    def _heuristic_estimate(text: str) -> int:
        """
        heuristic token Estimate

        Estimation rules based on character type:
        - English/ASCII: ~4 character/token
        - Chinese/CJK: ~1.5 character/token(After Chinese word segmentation, each word is about 1-2 token)
        - Others Unicode: ~2 character/token

        Args:
            text: text content

        Returns:
            estimated token Quantity
        """
        if not text:
            return 0

        ascii_chars = 0
        cjk_chars = 0
        other_chars = 0

        for char in text:
            code = ord(char)
            if code < 128:
                ascii_chars += 1
            elif 0x4E00 <= code <= 0x9FFF:  # CJK Unify Chinese characters
                cjk_chars += 1
            elif 0x3400 <= code <= 0x4DBF:  # CJK Expand A
                cjk_chars += 1
            elif 0x20000 <= code <= 0x2A6DF:  # CJK Expand B
                cjk_chars += 1
            elif 0x3000 <= code <= 0x303F:  # CJK punctuation
                cjk_chars += 1
            elif 0xFF00 <= code <= 0xFFEF:  # full-width characters
                cjk_chars += 1
            else:
                other_chars += 1

        # Estimating formula
        tokens = (
            ascii_chars / 4.0 +      # English appointment 4 character/token
            cjk_chars / 1.5 +        # Chinese about 1.5 character/token
            other_chars / 2.0        # Other approx. 2 character/token
        )

        # Return at least 1
        return max(1, int(tokens + 0.5))

    @staticmethod
    def estimate_messages_tokens(messages: list, model: str = "gpt-4") -> int:
        """
        Estimated message list token Quantity

        Includes message format overhead (role, separator, etc.)

        Args:
            messages: Message list, each message contains role and content
            model: Model name

        Returns:
            total token Quantity
        """
        total = 0

        for msg in messages:
            # The format overhead per message is approx. 4 tokens
            total += 4

            content = msg.get("content", "")
            if isinstance(content, str):
                total += TokenEstimator.count_tokens(content, model)
            elif isinstance(content, list):
                # multimodal messaging
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        total += TokenEstimator.count_tokens(part.get("text", ""), model)

        # Message list overhead
        total += 3

        return total
