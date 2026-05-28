from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path
from platformdirs import user_config_dir


@dataclass
class Profile:
    flags: dict[str, str] = field(default_factory=dict)


@dataclass
class ProfileStore:
    default: str = ""
    profiles: dict[str, Profile] = field(default_factory=dict)

    def get(self, name: str) -> Profile | None:
        return self.profiles.get(name)

    def set(self, name: str, profile: Profile) -> None:
        self.profiles[name] = profile

    def delete(self, name: str) -> None:
        self.profiles.pop(name, None)
        if self.default == name:
            self.default = ""

    def set_default(self, name: str) -> None:
        if name not in self.profiles:
            raise KeyError(f"Profile '{name}' does not exist")
        self.default = name

    def names(self) -> list[str]:
        return list(self.profiles.keys())

    def save(self, tool_name: str) -> None:
        path = profile_path(tool_name)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "default": self.default,
            "profiles": {
                name: {"flags": p.flags}
                for name, p in self.profiles.items()
            },
        }
        path.write_text(json.dumps(data, indent=2))


def profile_path(tool_name: str) -> Path:
    return Path(user_config_dir(tool_name)) / "profiles.json"


def load_profile_store(tool_name: str) -> ProfileStore:
    path = profile_path(tool_name)
    if not path.exists():
        return ProfileStore()
    data = json.loads(path.read_text())
    profiles = {
        name: Profile(flags=p.get("flags", {}))
        for name, p in data.get("profiles", {}).items()
    }
    return ProfileStore(default=data.get("default", ""), profiles=profiles)
