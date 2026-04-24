import json
import os
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any
from pathlib import Path


@dataclass
class ProxySettings:
    http_proxy: Optional[str] = None
    https_proxy: Optional[str] = None
    no_proxy: Optional[str] = None
    enabled: bool = False


@dataclass
class AppConfig:
    auto_check_interval: int = 30
    github_check_url: str = "https://github.com"
    github_api_url: str = "https://api.github.com"
    ping_host: str = "8.8.8.8"
    test_repo_url: str = "https://github.com/octocat/Hello-World.git"
    proxy: ProxySettings = None

    def __post_init__(self):
        if self.proxy is None:
            self.proxy = ProxySettings()


class ConfigManager:
    def __init__(self, config_dir: Optional[str] = None):
        if config_dir is None:
            config_dir = Path.home() / ".git_connection_manager"
        self.config_dir = Path(config_dir)
        self.config_file = self.config_dir / "config.json"
        self._config: Optional[AppConfig] = None
        self._load_config()

    def _load_config(self):
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                proxy_data = data.pop('proxy', {})
                proxy = ProxySettings(**proxy_data)
                self._config = AppConfig(**data, proxy=proxy)
            except (json.JSONDecodeError, KeyError, TypeError):
                self._config = AppConfig()
        else:
            self._config = AppConfig()

    def _save_config(self):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        data = asdict(self._config)
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @property
    def config(self) -> AppConfig:
        return self._config

    def update_config(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self._config, key):
                setattr(self._config, key, value)
        self._save_config()

    def update_proxy(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self._config.proxy, key):
                setattr(self._config.proxy, key, value)
        self._save_config()

    def get_proxy_dict(self) -> Dict[str, str]:
        if not self._config.proxy.enabled:
            return {}
        proxy_dict = {}
        if self._config.proxy.http_proxy:
            proxy_dict['http'] = self._config.proxy.http_proxy
        if self._config.proxy.https_proxy:
            proxy_dict['https'] = self._config.proxy.https_proxy
        return proxy_dict

    def reset_to_defaults(self):
        self._config = AppConfig()
        self._save_config()
