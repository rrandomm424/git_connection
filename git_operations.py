import os
import tempfile
import shutil
import threading
import subprocess
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

try:
    import git
    from git import Repo
    GITPYTHON_AVAILABLE = True
except ImportError:
    GITPYTHON_AVAILABLE = False


@dataclass
class GitOperationResult:
    operation: str
    success: bool
    timestamp: datetime
    duration_ms: Optional[float] = None
    error_message: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class GitOperations:
    def __init__(
        self,
        proxy_dict: Optional[Dict[str, str]] = None,
        test_repo_url: str = "https://github.com/octocat/Hello-World.git"
    ):
        self.proxy_dict = proxy_dict or {}
        self.test_repo_url = test_repo_url
        self._temp_dirs = []

    def set_proxy(self, proxy_dict: Dict[str, str]):
        self.proxy_dict = proxy_dict

    def _get_git_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        if self.proxy_dict:
            if 'http' in self.proxy_dict:
                env['HTTP_PROXY'] = self.proxy_dict['http']
                env['http_proxy'] = self.proxy_dict['http']
            if 'https' in self.proxy_dict:
                env['HTTPS_PROXY'] = self.proxy_dict['https']
                env['https_proxy'] = self.proxy_dict['https']
        return env

    def check_git_installed(self) -> Dict[str, Any]:
        result = {
            'installed': False,
            'version': None,
            'error': None
        }

        try:
            process = subprocess.Popen(
                ['git', '--version'],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            stdout, stderr = process.communicate(timeout=5)

            if process.returncode == 0:
                result['installed'] = True
                result['version'] = stdout.strip()
            else:
                result['error'] = f"Git检查失败: {stderr.strip()}"

        except FileNotFoundError:
            result['error'] = "Git未安装或不在PATH中"
        except Exception as e:
            result['error'] = f"检查Git时出错: {e}"

        return result

    def test_clone(self, repo_url: Optional[str] = None) -> GitOperationResult:
        start_time = datetime.now()
        target_url = repo_url or self.test_repo_url
        temp_dir = None

        try:
            temp_dir = tempfile.mkdtemp(prefix="git_test_clone_")
            self._temp_dirs.append(temp_dir)

            if GITPYTHON_AVAILABLE:
                env = self._get_git_env()
                Repo.clone_from(
                    target_url,
                    temp_dir,
                    depth=1,
                    env=env
                )
            else:
                env = self._get_git_env()
                process = subprocess.Popen(
                    ['git', 'clone', '--depth', '1', target_url, temp_dir],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=env
                )
                stdout, stderr = process.communicate(timeout=120)

                if process.returncode != 0:
                    raise Exception(f"Clone失败: {stderr.strip()}")

            duration = (datetime.now() - start_time).total_seconds() * 1000

            return GitOperationResult(
                operation="clone",
                success=True,
                timestamp=datetime.now(),
                duration_ms=duration,
                details={
                    'repo_url': target_url,
                    'clone_path': temp_dir
                }
            )

        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            return GitOperationResult(
                operation="clone",
                success=False,
                timestamp=datetime.now(),
                duration_ms=duration,
                error_message=str(e),
                details={
                    'repo_url': target_url
                }
            )

        finally:
            if temp_dir and temp_dir in self._temp_dirs:
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    self._temp_dirs.remove(temp_dir)
                except Exception:
                    pass

    def test_push(self, test_repo_path: Optional[str] = None) -> GitOperationResult:
        start_time = datetime.now()

        if test_repo_path is None:
            return GitOperationResult(
                operation="push",
                success=False,
                timestamp=datetime.now(),
                error_message="需要提供测试仓库路径"
            )

        repo_path = Path(test_repo_path)
        if not repo_path.exists():
            return GitOperationResult(
                operation="push",
                success=False,
                timestamp=datetime.now(),
                error_message=f"仓库路径不存在: {test_repo_path}"
            )

        try:
            test_file = repo_path / "git_connection_test.txt"
            with open(test_file, 'w', encoding='utf-8') as f:
                f.write(f"Test commit from GitConnectionManager - {datetime.now()}")

            if GITPYTHON_AVAILABLE:
                env = self._get_git_env()
                repo = Repo(repo_path)
                repo.index.add([str(test_file)])
                repo.index.commit("Test commit from GitConnectionManager")
                origin = repo.remote(name='origin')
                origin.push(env=env)
            else:
                env = self._get_git_env()
                subprocess.run(
                    ['git', 'add', '.'],
                    cwd=str(repo_path),
                    env=env,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                subprocess.run(
                    ['git', 'commit', '-m', 'Test commit from GitConnectionManager'],
                    cwd=str(repo_path),
                    env=env,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                subprocess.run(
                    ['git', 'push'],
                    cwd=str(repo_path),
                    env=env,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )

            duration = (datetime.now() - start_time).total_seconds() * 1000

            return GitOperationResult(
                operation="push",
                success=True,
                timestamp=datetime.now(),
                duration_ms=duration,
                details={
                    'repo_path': str(repo_path)
                }
            )

        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            return GitOperationResult(
                operation="push",
                success=False,
                timestamp=datetime.now(),
                duration_ms=duration,
                error_message=str(e),
                details={
                    'repo_path': str(repo_path)
                }
            )

    def test_fetch(self, repo_path: str) -> GitOperationResult:
        start_time = datetime.now()

        path = Path(repo_path)
        if not path.exists():
            return GitOperationResult(
                operation="fetch",
                success=False,
                timestamp=datetime.now(),
                error_message=f"仓库路径不存在: {repo_path}"
            )

        try:
            if GITPYTHON_AVAILABLE:
                env = self._get_git_env()
                repo = Repo(repo_path)
                origin = repo.remote(name='origin')
                origin.fetch(env=env)
            else:
                env = self._get_git_env()
                subprocess.run(
                    ['git', 'fetch'],
                    cwd=repo_path,
                    env=env,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )

            duration = (datetime.now() - start_time).total_seconds() * 1000

            return GitOperationResult(
                operation="fetch",
                success=True,
                timestamp=datetime.now(),
                duration_ms=duration
            )

        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            return GitOperationResult(
                operation="fetch",
                success=False,
                timestamp=datetime.now(),
                duration_ms=duration,
                error_message=str(e)
            )

    def cleanup_temp_dirs(self):
        for temp_dir in self._temp_dirs[:]:
            try:
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir, ignore_errors=True)
                self._temp_dirs.remove(temp_dir)
            except Exception:
                pass

    def __del__(self):
        self.cleanup_temp_dirs()
