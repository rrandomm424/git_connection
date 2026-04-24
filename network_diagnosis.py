import socket
import subprocess
import platform
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class DiagnosisResult:
    category: str
    issue: str
    severity: str
    suggestion: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FullDiagnosis:
    timestamp: datetime
    overall_status: str
    results: List[DiagnosisResult]
    summary: str


class NetworkDiagnosis:
    def __init__(self, proxy_dict: Optional[Dict[str, str]] = None):
        self.proxy_dict = proxy_dict or {}
        self.system = platform.system().lower()

    def set_proxy(self, proxy_dict: Dict[str, str]):
        self.proxy_dict = proxy_dict

    def diagnose_dns(self) -> List[DiagnosisResult]:
        results = []

        try:
            socket.gethostbyname('github.com')
        except socket.gaierror as e:
            results.append(DiagnosisResult(
                category="DNS",
                issue="DNS解析失败",
                severity="critical",
                suggestion="检查DNS设置，尝试使用公共DNS（如8.8.8.8或114.114.114.114）",
                details={"error": str(e)}
            ))

        try:
            socket.gethostbyname('api.github.com')
        except socket.gaierror as e:
            results.append(DiagnosisResult(
                category="DNS",
                issue="GitHub API DNS解析失败",
                severity="high",
                suggestion="检查DNS设置或尝试使用代理",
                details={"error": str(e)}
            ))

        return results

    def diagnose_connectivity(self) -> List[DiagnosisResult]:
        results = []

        common_ports = [80, 443, 22]
        hosts = ['github.com', 'api.github.com']

        for host in hosts:
            for port in common_ports:
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(5)
                    result = sock.connect_ex((host, port))
                    sock.close()

                    if result != 0:
                        port_name = {80: 'HTTP', 443: 'HTTPS', 22: 'SSH'}.get(port, str(port))
                        results.append(DiagnosisResult(
                            category="Connectivity",
                            issue=f"无法连接到 {host}:{port} ({port_name})",
                            severity="high" if port in [443, 22] else "medium",
                            suggestion=f"检查防火墙设置，{port_name}端口可能被阻止",
                            details={"host": host, "port": port, "error_code": result}
                        ))
                except Exception as e:
                    results.append(DiagnosisResult(
                        category="Connectivity",
                        issue=f"连接测试出错: {host}:{port}",
                        severity="medium",
                        suggestion="检查网络连接",
                        details={"error": str(e)}
                    ))

        return results

    def diagnose_proxy(self) -> List[DiagnosisResult]:
        results = []

        if not self.proxy_dict:
            results.append(DiagnosisResult(
                category="Proxy",
                issue="未配置代理",
                severity="info",
                suggestion="如果在中国大陆，建议配置代理以访问GitHub",
                details={}
            ))
            return results

        for proxy_type, proxy_url in self.proxy_dict.items():
            if not proxy_url:
                continue

            try:
                if '://' in proxy_url:
                    proxy_parts = proxy_url.split('://')[1].split('@')[-1].split(':')
                    if len(proxy_parts) >= 2:
                        proxy_host = proxy_parts[0]
                        try:
                            proxy_port = int(proxy_parts[1])
                        except ValueError:
                            results.append(DiagnosisResult(
                                category="Proxy",
                                issue=f"代理端口格式错误: {proxy_url}",
                                severity="critical",
                                suggestion="检查代理地址格式，应为 host:port",
                                details={"proxy_url": proxy_url}
                            ))
                            continue

                        try:
                            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                            sock.settimeout(5)
                            result = sock.connect_ex((proxy_host, proxy_port))
                            sock.close()

                            if result != 0:
                                results.append(DiagnosisResult(
                                    category="Proxy",
                                    issue=f"无法连接到代理服务器: {proxy_host}:{proxy_port}",
                                    severity="critical",
                                    suggestion="检查代理服务是否运行，地址和端口是否正确",
                                    details={"proxy_host": proxy_host, "proxy_port": proxy_port}
                                ))
                        except Exception as e:
                            results.append(DiagnosisResult(
                                category="Proxy",
                                issue=f"代理连接测试出错",
                                severity="high",
                                suggestion="检查代理配置",
                                details={"error": str(e)}
                            ))
                else:
                    results.append(DiagnosisResult(
                        category="Proxy",
                        issue=f"代理地址格式不完整: {proxy_url}",
                        severity="high",
                        suggestion="代理地址应包含协议（如 http:// 或 socks5://）",
                        details={"proxy_url": proxy_url}
                    ))

            except Exception as e:
                results.append(DiagnosisResult(
                    category="Proxy",
                    issue=f"代理配置解析错误",
                    severity="medium",
                    suggestion="检查代理地址格式",
                    details={"error": str(e)}
                ))

        return results

    def diagnose_git_config(self) -> List[DiagnosisResult]:
        results = []

        try:
            process = subprocess.Popen(
                ['git', 'config', '--global', '--list'],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            stdout, stderr = process.communicate(timeout=5)

            if process.returncode == 0:
                git_config = {}
                for line in stdout.strip().split('\n'):
                    if '=' in line:
                        key, value = line.split('=', 1)
                        git_config[key] = value

                http_proxy = git_config.get('http.proxy')
                https_proxy = git_config.get('https.proxy')

                if self.proxy_dict:
                    expected_http = self.proxy_dict.get('http')
                    expected_https = self.proxy_dict.get('https')

                    if expected_http and http_proxy != expected_http:
                        results.append(DiagnosisResult(
                            category="GitConfig",
                            issue="Git HTTP代理配置与应用设置不一致",
                            severity="medium",
                            suggestion=f"使用应用中的代理配置更新Git设置，当前Git代理: {http_proxy}",
                            details={"git_proxy": http_proxy, "app_proxy": expected_http}
                        ))

                    if expected_https and https_proxy != expected_https:
                        results.append(DiagnosisResult(
                            category="GitConfig",
                            issue="Git HTTPS代理配置与应用设置不一致",
                            severity="medium",
                            suggestion=f"使用应用中的代理配置更新Git设置，当前Git代理: {https_proxy}",
                            details={"git_proxy": https_proxy, "app_proxy": expected_https}
                        ))
                else:
                    if http_proxy or https_proxy:
                        results.append(DiagnosisResult(
                            category="GitConfig",
                            issue="Git配置了代理但应用未启用代理",
                            severity="low",
                            suggestion="如果不需要代理，可以清除Git代理设置",
                            details={"http_proxy": http_proxy, "https_proxy": https_proxy}
                        ))
            else:
                results.append(DiagnosisResult(
                    category="GitConfig",
                    issue="无法读取Git全局配置",
                    severity="low",
                    suggestion="检查Git安装是否正确",
                    details={"error": stderr.strip()}
                ))

        except FileNotFoundError:
            results.append(DiagnosisResult(
                category="GitConfig",
                issue="Git未安装",
                severity="critical",
                suggestion="请先安装Git: https://git-scm.com/downloads",
                details={}
            ))
        except Exception as e:
            results.append(DiagnosisResult(
                category="GitConfig",
                issue="检查Git配置时出错",
                severity="low",
                suggestion="检查Git安装",
                details={"error": str(e)}
            ))

        return results

    def diagnose_ssl(self) -> List[DiagnosisResult]:
        results = []

        try:
            import ssl
            import urllib.request

            context = ssl.create_default_context()

            req = urllib.request.Request(
                'https://github.com',
                headers={'User-Agent': 'GitConnectionManager/1.0'}
            )

            with urllib.request.urlopen(req, context=context, timeout=10) as response:
                if response.status != 200:
                    results.append(DiagnosisResult(
                        category="SSL",
                        issue=f"GitHub返回非200状态码: {response.status}",
                        severity="medium",
                        suggestion="可能是网络限制或GitHub服务问题",
                        details={"status_code": response.status}
                    ))

        except ssl.SSLError as e:
            results.append(DiagnosisResult(
                category="SSL",
                issue="SSL证书验证失败",
                severity="high",
                suggestion="检查系统时间是否正确，或尝试更新CA证书",
                details={"error": str(e)}
            ))
        except urllib.error.URLError as e:
            results.append(DiagnosisResult(
                category="SSL",
                issue=f"URL错误: {e.reason}",
                severity="medium",
                suggestion="检查网络连接和DNS设置",
                details={"error": str(e)}
            ))
        except Exception as e:
            results.append(DiagnosisResult(
                category="SSL",
                issue="SSL/连接测试出错",
                severity="low",
                suggestion="检查网络连接",
                details={"error": str(e)}
            ))

        return results

    def run_full_diagnosis(self) -> FullDiagnosis:
        all_results = []

        all_results.extend(self.diagnose_dns())
        all_results.extend(self.diagnose_connectivity())
        all_results.extend(self.diagnose_proxy())
        all_results.extend(self.diagnose_git_config())
        all_results.extend(self.diagnose_ssl())

        critical_issues = [r for r in all_results if r.severity == "critical"]
        high_issues = [r for r in all_results if r.severity == "high"]
        medium_issues = [r for r in all_results if r.severity == "medium"]

        if critical_issues:
            overall_status = "critical"
            summary = f"发现 {len(critical_issues)} 个严重问题，需要立即处理"
        elif high_issues:
            overall_status = "poor"
            summary = f"发现 {len(high_issues)} 个高优先级问题"
        elif medium_issues:
            overall_status = "fair"
            summary = f"发现 {len(medium_issues)} 个中等优先级问题"
        else:
            overall_status = "good"
            summary = "所有检查通过，网络连接正常"

        return FullDiagnosis(
            timestamp=datetime.now(),
            overall_status=overall_status,
            results=all_results,
            summary=summary
        )

    def get_quick_suggestions(self, diagnosis: FullDiagnosis) -> List[str]:
        suggestions = []

        critical_issues = [r for r in diagnosis.results if r.severity == "critical"]
        high_issues = [r for r in diagnosis.results if r.severity == "high"]

        for issue in critical_issues + high_issues:
            suggestions.append(f"[{issue.category}] {issue.issue}: {issue.suggestion}")

        return suggestions
