import threading
import time
import subprocess
import platform
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass
from datetime import datetime

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


@dataclass
class NetworkStatus:
    timestamp: datetime
    is_connected: bool
    latency_ms: Optional[float] = None
    packet_loss: float = 0.0
    download_speed: Optional[float] = None
    upload_speed: Optional[float] = None


class NetworkMonitor:
    def __init__(self, ping_host: str = "8.8.8.8", ping_count: int = 4):
        self.ping_host = ping_host
        self.ping_count = ping_count
        self._stop_event = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None
        self._status_callback: Optional[Callable[[NetworkStatus], None]] = None
        self._latest_status: Optional[NetworkStatus] = None

    def set_status_callback(self, callback: Callable[[NetworkStatus], None]):
        self._status_callback = callback

    def ping(self) -> Dict[str, Any]:
        system = platform.system().lower()
        result = {
            'success': False,
            'latency_ms': None,
            'packet_loss': 100.0,
            'min_latency': None,
            'avg_latency': None,
            'max_latency': None
        }

        try:
            if system == 'windows':
                command = ['ping', '-n', str(self.ping_count), self.ping_host]
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                stdout, stderr = process.communicate(timeout=10)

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
                        elif '平均 = ' in line or 'Average = ' in line:
                            if '平均 = ' in line:
                                try:
                                    avg = float(line.split('平均 = ')[1].split('ms')[0])
                                    result['avg_latency'] = avg
                                except (IndexError, ValueError):
                                    pass
                            if 'Average = ' in line:
                                try:
                                    avg = float(line.split('Average = ')[1].split('ms')[0])
                                    result['avg_latency'] = avg
                                except (IndexError, ValueError):
                                    pass

                    if latencies:
                        result['success'] = True
                        result['latency_ms'] = sum(latencies) / len(latencies)
                        result['min_latency'] = min(latencies)
                        result['max_latency'] = max(latencies)
                        result['packet_loss'] = ((self.ping_count - len(latencies)) / self.ping_count) * 100
                    elif result['avg_latency'] is not None:
                        result['success'] = True
                        result['latency_ms'] = result['avg_latency']

            else:
                command = ['ping', '-c', str(self.ping_count), self.ping_host]
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                stdout, stderr = process.communicate(timeout=10)

                if process.returncode == 0:
                    lines = stdout.split('\n')
                    latencies = []

                    for line in lines:
                        line = line.strip()
                        if 'time=' in line:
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
                        result['min_latency'] = min(latencies)
                        result['max_latency'] = max(latencies)
                        result['packet_loss'] = ((self.ping_count - len(latencies)) / self.ping_count) * 100

        except subprocess.TimeoutExpired:
            pass
        except Exception:
            pass

        return result

    def check_internet_connection(self) -> bool:
        if not REQUESTS_AVAILABLE:
            ping_result = self.ping()
            return ping_result['success']

        try:
            response = requests.get(
                'https://www.google.com',
                timeout=5,
                stream=True
            )
            return response.status_code == 200
        except Exception:
            try:
                response = requests.get(
                    'https://www.baidu.com',
                    timeout=5,
                    stream=True
                )
                return response.status_code == 200
            except Exception:
                ping_result = self.ping()
                return ping_result['success']

    def get_network_status(self) -> NetworkStatus:
        is_connected = self.check_internet_connection()
        ping_result = self.ping()

        status = NetworkStatus(
            timestamp=datetime.now(),
            is_connected=is_connected,
            latency_ms=ping_result.get('latency_ms'),
            packet_loss=ping_result.get('packet_loss', 100.0)
        )

        self._latest_status = status
        return status

    @property
    def latest_status(self) -> Optional[NetworkStatus]:
        return self._latest_status

    def start_monitoring(self, interval_seconds: int = 5):
        if self._monitor_thread and self._monitor_thread.is_alive():
            return

        self._stop_event.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(interval_seconds,),
            daemon=True
        )
        self._monitor_thread.start()

    def stop_monitoring(self):
        self._stop_event.set()
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
            self._monitor_thread = None

    def _monitor_loop(self, interval_seconds: int):
        while not self._stop_event.is_set():
            try:
                status = self.get_network_status()
                if self._status_callback:
                    self._status_callback(status)
            except Exception:
                pass

            self._stop_event.wait(interval_seconds)

    def is_monitoring(self) -> bool:
        return self._monitor_thread is not None and self._monitor_thread.is_alive()
