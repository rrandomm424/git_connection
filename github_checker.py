import threading
import time
import subprocess
import platform
from typing import Optional, Callable, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


@dataclass
class GitHubStatus:
    timestamp: datetime
    is_connected: bool
    web_status: Optional[Dict[str, Any]] = None
    api_status: Optional[Dict[str, Any]] = None
    ping_status: Optional[Dict[str, Any]] = None
    dns_status: Optional[Dict[str, Any]] = None
    overall_health: str = "unknown"


class GitHubChecker:
    def __init__(
        self,
        github_url: str = "https://github.com",
        github_api_url: str = "https://api.github.com",
        proxy_dict: Optional[Dict[str, str]] = None
    ):
        self.github_url = github_url
        self.github_api_url = github_api_url
        self.proxy_dict = proxy_dict or {}
        self._stop_event = threading.Event()
        self._check_thread: Optional[threading.Thread] = None
        self._status_callback: Optional[Callable[[GitHubStatus], None]] = None
        self._latest_status: Optional[GitHubStatus] = None

    def set_proxy(self, proxy_dict: Dict[str, str]):
        self.proxy_dict = proxy_dict

    def set_status_callback(self, callback: Callable[[GitHubStatus], None]):
        self._status_callback = callback

    def _get_host_from_url(self, url: str) -> str:
        parsed = urlparse(url)
        return parsed.hostname or "github.com"

    def check_dns(self) -> Dict[str, Any]:
        result = {
            'success': False,
            'error': None,
            'resolved_ips': []
        }

        try:
            import socket
            host = self._get_host_from_url(self.github_url)
            resolved = socket.gethostbyname_ex(host)
            result['resolved_ips'] = resolved[2]
            result['success'] = True
        except socket.gaierror as e:
            result['error'] = f"DNS解析失败: {e}"
        except Exception as e:
            result['error'] = f"DNS检查错误: {e}"

        return result

    def check_ping(self) -> Dict[str, Any]:
        host = self._get_host_from_url(self.github_url)
        system = platform.system().lower()
        result = {
            'success': False,
            'latency_ms': None,
            'packet_loss': 100.0,
            'error': None
        }

        try:
            if system == 'windows':
                command = ['ping', '-n', '4', '-w', '2000', host]
            else:
                command = ['ping', '-c', '4', '-W', '2', host]

            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            stdout, stderr = process.communicate(timeout=15)

            if process.returncode == 0:
                lines = stdout.split('\n')
                latencies = []

                for line in lines:
                    line = line.strip()
                    if 'time=' in line and 'TTL=' in line:
                        parts = line.split()
                        for part in parts:
                            if part.startswith('time='):
                                try:
                                    latency = float(part.replace('time=', '').replace('ms', ''))
                                    latencies.append(latency)
                                except ValueError:
                                    pass

                if latencies:
                    result['success'] = True
                    result['latency_ms'] = sum(latencies) / len(latencies)
                    result['packet_loss'] = ((4 - len(latencies)) / 4) * 100
            else:
                result['error'] = f"Ping失败，返回码: {process.returncode}"

        except subprocess.TimeoutExpired:
            result['error'] = "Ping超时"
        except Exception as e:
            result['error'] = f"Ping错误: {e}"

        return result

    def check_web(self) -> Dict[str, Any]:
        result = {
            'success': False,
            'status_code': None,
            'response_time_ms': None,
            'error': None
        }

        if not REQUESTS_AVAILABLE:
            result['error'] = "requests库未安装"
            return result

        try:
            import time as time_module
            start_time = time_module.time()

            response = requests.get(
                self.github_url,
                timeout=10,
                proxies=self.proxy_dict,
                headers={
                    'User-Agent': 'GitConnectionManager/1.0'
                },
                stream=True
            )

            elapsed = (time_module.time() - start_time) * 1000
            result['status_code'] = response.status_code
            result['response_time_ms'] = elapsed
            result['success'] = response.status_code == 200

        except requests.exceptions.Timeout:
            result['error'] = "连接超时"
        except requests.exceptions.ProxyError as e:
            result['error'] = f"代理错误: {e}"
        except requests.exceptions.SSLError as e:
            result['error'] = f"SSL错误: {e}"
        except requests.exceptions.ConnectionError as e:
            result['error'] = f"连接错误: {e}"
        except Exception as e:
            result['error'] = f"未知错误: {e}"

        return result

    def check_api(self) -> Dict[str, Any]:
        result = {
            'success': False,
            'status_code': None,
            'response_time_ms': None,
            'rate_limit': None,
            'error': None
        }

        if not REQUESTS_AVAILABLE:
            result['error'] = "requests库未安装"
            return result

        try:
            import time as time_module
            start_time = time_module.time()

            response = requests.get(
                f"{self.github_api_url}/rate_limit",
                timeout=10,
                proxies=self.proxy_dict,
                headers={
                    'User-Agent': 'GitConnectionManager/1.0'
                }
            )

            elapsed = (time_module.time() - start_time) * 1000
            result['status_code'] = response.status_code
            result['response_time_ms'] = elapsed
            result['success'] = response.status_code == 200

            if response.status_code == 200:
                try:
                    data = response.json()
                    result['rate_limit'] = data.get('rate', {})
                except Exception:
                    pass

        except requests.exceptions.Timeout:
            result['error'] = "API连接超时"
        except requests.exceptions.ProxyError as e:
            result['error'] = f"代理错误: {e}"
        except requests.exceptions.SSLError as e:
            result['error'] = f"SSL错误: {e}"
        except requests.exceptions.ConnectionError as e:
            result['error'] = f"连接错误: {e}"
        except Exception as e:
            result['error'] = f"未知错误: {e}"

        return result

    def check_all(self) -> GitHubStatus:
        dns_status = self.check_dns()
        ping_status = self.check_ping()
        web_status = self.check_web()
        api_status = self.check_api()

        success_checks = 0
        total_checks = 0

        if dns_status.get('success'):
            success_checks += 1
        total_checks += 1

        if ping_status.get('success'):
            success_checks += 1
        total_checks += 1

        if web_status.get('success'):
            success_checks += 1
        total_checks += 1

        if api_status.get('success'):
            success_checks += 1
        total_checks += 1

        health_ratio = success_checks / total_checks if total_checks > 0 else 0
        if health_ratio >= 0.75:
            overall_health = "excellent"
        elif health_ratio >= 0.5:
            overall_health = "good"
        elif health_ratio >= 0.25:
            overall_health = "poor"
        else:
            overall_health = "critical"

        status = GitHubStatus(
            timestamp=datetime.now(),
            is_connected=health_ratio > 0,
            web_status=web_status,
            api_status=api_status,
            ping_status=ping_status,
            dns_status=dns_status,
            overall_health=overall_health
        )

        self._latest_status = status
        return status

    @property
    def latest_status(self) -> Optional[GitHubStatus]:
        return self._latest_status

    def start_auto_check(self, interval_seconds: int = 30):
        if self._check_thread and self._check_thread.is_alive():
            return

        self._stop_event.clear()
        self._check_thread = threading.Thread(
            target=self._auto_check_loop,
            args=(interval_seconds,),
            daemon=True
        )
        self._check_thread.start()

    def stop_auto_check(self):
        self._stop_event.set()
        if self._check_thread:
            self._check_thread.join(timeout=5)
            self._check_thread = None

    def _auto_check_loop(self, interval_seconds: int):
        while not self._stop_event.is_set():
            try:
                status = self.check_all()
                if self._status_callback:
                    self._status_callback(status)
            except Exception:
                pass

            self._stop_event.wait(interval_seconds)

    def is_auto_check_running(self) -> bool:
        return self._check_thread is not None and self._check_thread.is_alive()
