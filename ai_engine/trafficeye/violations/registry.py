"""Plugin registry for discovering and instantiating violation rules."""

from typing import Any

from trafficeye.violations.base_rule import BaseViolationRule
from trafficeye.violations.no_helmet import NoHelmetRule
from trafficeye.violations.over_speed import OverSpeedRule
from trafficeye.violations.red_light import RedLightRule
from trafficeye.violations.stop_line import StopLineRule
from trafficeye.violations.triple_riding import TripleRidingRule
from trafficeye.violations.wrong_way import WrongWayRule


class RuleRegistry:
    """Central registry mapping rule codes and config keys to rule classes."""

    def __init__(self) -> None:
        self._rules: dict[str, type[BaseViolationRule]] = {}
        self._aliases: dict[str, str] = {
            "red_light": "RED_LIGHT",
            "wrong_way": "WRONG_WAY",
            "no_helmet": "NO_HELMET",
            "over_speed": "OVER_SPEED",
            "triple_riding": "TRIPLE_RIDING",
            "stop_line": "STOP_LINE",
        }

    def register(self, rule_cls: type[BaseViolationRule], config_key: str | None = None) -> None:
        """Register a BaseViolationRule subclass."""
        self._rules[rule_cls.code] = rule_cls
        if config_key:
            self._aliases[config_key.lower()] = rule_cls.code

    def available_codes(self) -> list[str]:
        """Return all registered violation rule codes."""
        return sorted(self._rules.keys())

    def build_enabled(
        self,
        enabled_cfg: dict[str, Any] | None = None,
        thresholds: dict[str, Any] | None = None,
    ) -> list[BaseViolationRule]:
        """Instantiate all rules enabled in configuration."""
        cfg = {str(k).lower(): bool(v) for k, v in (enabled_cfg or {}).items()}
        active: list[BaseViolationRule] = []
        for code, rule_cls in self._rules.items():
            alias_keys = [k for k, v in self._aliases.items() if v == code]
            enabled = rule_cls.default_enabled
            for key in [code.lower(), *alias_keys]:
                if key in cfg:
                    enabled = cfg[key]
                    break
            if enabled:
                active.append(rule_cls(thresholds=thresholds))
        return active


def default_rule_registry() -> RuleRegistry:
    """Return a RuleRegistry populated with all built-in TrafficEye AI rules."""
    registry = RuleRegistry()
    registry.register(RedLightRule, "red_light")
    registry.register(WrongWayRule, "wrong_way")
    registry.register(NoHelmetRule, "no_helmet")
    registry.register(OverSpeedRule, "over_speed")
    registry.register(TripleRidingRule, "triple_riding")
    registry.register(StopLineRule, "stop_line")
    return registry
