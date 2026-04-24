import sys
import os
from datetime import datetime
from typing import Optional, Dict, Any

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QGroupBox, QLabel, QPushButton, QTextEdit,
    QLineEdit, QCheckBox, QSpinBox, QComboBox, QFormLayout,
    QScrollArea, QFrame, QMessageBox, QProgressBar, QSplitter,
    QFileDialog
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread
from PyQt5.QtGui import QFont, QColor, QPalette

from config_manager import ConfigManager, AppConfig, ProxySettings
from network_monitor import NetworkMonitor, NetworkStatus
from github_checker import GitHubChecker, GitHubStatus
from git_operations import GitOperations, GitOperationResult
from network_diagnosis import NetworkDiagnosis, FullDiagnosis, DiagnosisResult


class WorkerSignals(QObject):
    network_status = pyqtSignal(object)
    github_status = pyqtSignal(object)
    git_result = pyqtSignal(object)
    diagnosis_result = pyqtSignal(object)
    error = pyqtSignal(str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.config_manager = ConfigManager()
        self.config = self.config_manager.config

        self.network_monitor = NetworkMonitor(ping_host=self.config.ping_host)
        self.github_checker = GitHubChecker(
            github_url=self.config.github_check_url,
            github_api_url=self.config.github_api_url,
            proxy_dict=self.config_manager.get_proxy_dict()
        )
        self.git_operations = GitOperations(
            proxy_dict=self.config_manager.get_proxy_dict(),
            test_repo_url=self.config.test_repo_url
        )
        self.network_diagnosis = NetworkDiagnosis(
            proxy_dict=self.config_manager.get_proxy_dict()
        )

        self.signals = WorkerSignals()
        self.signals.network_status.connect(self.on_network_status)
        self.signals.github_status.connect(self.on_github_status)
        self.signals.git_result.connect(self.on_git_result)
        self.signals.diagnosis_result.connect(self.on_diagnosis_result)
        self.signals.error.connect(self.show_error)

        self.network_timer = QTimer(self)
        self.network_timer.timeout.connect(self.check_network)

        self.github_timer = QTimer(self)
        self.github_timer.timeout.connect(self.check_github)

        self.init_ui()
        self.setup_connections()

        self.check_network()
        self.check_github()

        if self.config.auto_check_interval > 0:
            self.start_auto_check()

    def init_ui(self):
        self.setWindowTitle("Git 连接管理器")
        self.setMinimumSize(1000, 700)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #ccc;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QPushButton {
                background-color: #0078d4;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
            QTextEdit {
                font-family: Consolas, monospace;
                font-size: 12px;
            }
            QLineEdit {
                padding: 5px;
                border: 1px solid #ccc;
                border-radius: 4px;
            }
            QLineEdit:focus {
                border-color: #0078d4;
            }
            QTabWidget::pane {
                border: 1px solid #ccc;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                border: 1px solid #ccc;
                padding: 8px 16px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: white;
                border-bottom-color: white;
            }
            QProgressBar {
                border: 1px solid #ccc;
                border-radius: 4px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #0078d4;
            }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        self.tab_widget = QTabWidget()

        self.status_tab = self.create_status_tab()
        self.tab_widget.addTab(self.status_tab, "状态监控")

        self.proxy_tab = self.create_proxy_tab()
        self.tab_widget.addTab(self.proxy_tab, "代理配置")

        self.git_test_tab = self.create_git_test_tab()
        self.tab_widget.addTab(self.git_test_tab, "Git测试")

        self.diagnosis_tab = self.create_diagnosis_tab()
        self.tab_widget.addTab(self.diagnosis_tab, "网络诊断")

        self.settings_tab = self.create_settings_tab()
        self.tab_widget.addTab(self.settings_tab, "设置")

        main_layout.addWidget(self.tab_widget)

        status_bar = self.statusBar()
        status_bar.showMessage("就绪")

    def create_status_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        splitter = QSplitter(Qt.Vertical)

        network_group = QGroupBox("网络状态")
        network_layout = QVBoxLayout(network_group)

        network_info_layout = QHBoxLayout()

        self.network_status_label = QLabel("网络状态: 检测中...")
        self.network_status_label.setFont(QFont("Arial", 14, QFont.Bold))
        network_info_layout.addWidget(self.network_status_label)

        self.network_latency_label = QLabel("延迟: -- ms")
        network_info_layout.addWidget(self.network_latency_label)

        self.network_packet_loss_label = QLabel("丢包率: --%")
        network_info_layout.addWidget(self.network_packet_loss_label)

        network_info_layout.addStretch()
        network_layout.addLayout(network_info_layout)

        network_buttons_layout = QHBoxLayout()
        self.check_network_btn = QPushButton("立即检测网络")
        network_buttons_layout.addWidget(self.check_network_btn)
        network_buttons_layout.addStretch()
        network_layout.addLayout(network_buttons_layout)

        splitter.addWidget(network_group)

        github_group = QGroupBox("GitHub 连接状态")
        github_layout = QVBoxLayout(github_group)

        github_status_layout = QHBoxLayout()

        self.github_status_label = QLabel("GitHub状态: 检测中...")
        self.github_status_label.setFont(QFont("Arial", 14, QFont.Bold))
        github_status_layout.addWidget(self.github_status_label)

        self.github_health_label = QLabel("健康状况: --")
        github_status_layout.addWidget(self.github_health_label)

        github_status_layout.addStretch()
        github_layout.addLayout(github_status_layout)

        github_details_layout = QHBoxLayout()

        dns_group = QGroupBox("DNS")
        dns_layout = QVBoxLayout(dns_group)
        self.dns_status_label = QLabel("状态: --")
        dns_layout.addWidget(self.dns_status_label)
        github_details_layout.addWidget(dns_group)

        ping_group = QGroupBox("Ping")
        ping_layout = QVBoxLayout(ping_group)
        self.ping_status_label = QLabel("状态: --")
        self.ping_latency_label = QLabel("延迟: -- ms")
        ping_layout.addWidget(self.ping_status_label)
        ping_layout.addWidget(self.ping_latency_label)
        github_details_layout.addWidget(ping_group)

        web_group = QGroupBox("Web访问")
        web_layout = QVBoxLayout(web_group)
        self.web_status_label = QLabel("状态: --")
        self.web_response_label = QLabel("响应: -- ms")
        web_layout.addWidget(self.web_status_label)
        web_layout.addWidget(self.web_response_label)
        github_details_layout.addWidget(web_group)

        api_group = QGroupBox("API访问")
        api_layout = QVBoxLayout(api_group)
        self.api_status_label = QLabel("状态: --")
        self.api_response_label = QLabel("响应: -- ms")
        api_layout.addWidget(self.api_status_label)
        api_layout.addWidget(self.api_response_label)
        github_details_layout.addWidget(api_group)

        github_layout.addLayout(github_details_layout)

        github_buttons_layout = QHBoxLayout()
        self.check_github_btn = QPushButton("立即检测GitHub")
        github_buttons_layout.addWidget(self.check_github_btn)
        github_buttons_layout.addStretch()
        github_layout.addLayout(github_buttons_layout)

        splitter.addWidget(github_group)

        log_group = QGroupBox("检测日志")
        log_layout = QVBoxLayout(log_group)

        self.status_log_text = QTextEdit()
        self.status_log_text.setReadOnly(True)
        log_layout.addWidget(self.status_log_text)

        log_buttons_layout = QHBoxLayout()
        self.clear_log_btn = QPushButton("清除日志")
        log_buttons_layout.addWidget(self.clear_log_btn)
        log_buttons_layout.addStretch()
        log_layout.addLayout(log_buttons_layout)

        splitter.addWidget(log_group)

        layout.addWidget(splitter)

        return widget

    def create_proxy_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        proxy_group = QGroupBox("代理设置")
        proxy_layout = QFormLayout(proxy_group)

        self.enable_proxy_check = QCheckBox("启用代理")
        self.enable_proxy_check.setChecked(self.config.proxy.enabled)
        proxy_layout.addRow(self.enable_proxy_check)

        self.http_proxy_edit = QLineEdit()
        self.http_proxy_edit.setPlaceholderText("例如: http://127.0.0.1:7890")
        if self.config.proxy.http_proxy:
            self.http_proxy_edit.setText(self.config.proxy.http_proxy)
        proxy_layout.addRow("HTTP 代理:", self.http_proxy_edit)

        self.https_proxy_edit = QLineEdit()
        self.https_proxy_edit.setPlaceholderText("例如: http://127.0.0.1:7890")
        if self.config.proxy.https_proxy:
            self.https_proxy_edit.setText(self.config.proxy.https_proxy)
        proxy_layout.addRow("HTTPS 代理:", self.https_proxy_edit)

        self.no_proxy_edit = QLineEdit()
        self.no_proxy_edit.setPlaceholderText("例如: localhost,127.0.0.1")
        if self.config.proxy.no_proxy:
            self.no_proxy_edit.setText(self.config.proxy.no_proxy)
        proxy_layout.addRow("不使用代理:", self.no_proxy_edit)

        layout.addWidget(proxy_group)

        preset_group = QGroupBox("常用代理预设")
        preset_layout = QHBoxLayout(preset_group)

        self.preset_combo = QComboBox()
        self.preset_combo.addItem("自定义", "")
        self.preset_combo.addItem("Clash 默认 (7890)", "http://127.0.0.1:7890")
        self.preset_combo.addItem("V2Ray 默认 (10808)", "socks5://127.0.0.1:10808")
        self.preset_combo.addItem("Shadowsocks 默认 (1080)", "socks5://127.0.0.1:1080")
        preset_layout.addWidget(QLabel("选择预设:"))
        preset_layout.addWidget(self.preset_combo)

        self.apply_preset_btn = QPushButton("应用预设")
        preset_layout.addWidget(self.apply_preset_btn)
        preset_layout.addStretch()

        layout.addWidget(preset_group)

        git_proxy_group = QGroupBox("Git 代理配置")
        git_proxy_layout = QVBoxLayout(git_proxy_group)

        git_proxy_info = QLabel("将当前代理配置应用到 Git 全局设置")
        git_proxy_layout.addWidget(git_proxy_info)

        git_proxy_buttons = QHBoxLayout()
        self.apply_to_git_btn = QPushButton("应用到 Git")
        git_proxy_buttons.addWidget(self.apply_to_git_btn)

        self.clear_git_proxy_btn = QPushButton("清除 Git 代理")
        git_proxy_buttons.addWidget(self.clear_git_proxy_btn)
        git_proxy_buttons.addStretch()

        git_proxy_layout.addLayout(git_proxy_buttons)
        layout.addWidget(git_proxy_group)

        proxy_buttons_layout = QHBoxLayout()
        self.save_proxy_btn = QPushButton("保存代理设置")
        proxy_buttons_layout.addWidget(self.save_proxy_btn)

        self.test_proxy_btn = QPushButton("测试代理连接")
        proxy_buttons_layout.addWidget(self.test_proxy_btn)
        proxy_buttons_layout.addStretch()

        layout.addLayout(proxy_buttons_layout)

        self.proxy_log_text = QTextEdit()
        self.proxy_log_text.setReadOnly(True)
        self.proxy_log_text.setPlaceholderText("代理操作日志...")
        layout.addWidget(self.proxy_log_text)

        layout.addStretch()

        return widget

    def create_git_test_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        git_info_group = QGroupBox("Git 安装状态")
        git_info_layout = QHBoxLayout(git_info_group)

        self.git_status_label = QLabel("Git 状态: 检测中...")
        self.git_status_label.setFont(QFont("Arial", 12, QFont.Bold))
        git_info_layout.addWidget(self.git_status_label)

        self.git_version_label = QLabel("版本: --")
        git_info_layout.addWidget(self.git_version_label)

        self.check_git_btn = QPushButton("重新检测 Git")
        git_info_layout.addWidget(self.check_git_btn)
        git_info_layout.addStretch()

        layout.addWidget(git_info_group)

        clone_test_group = QGroupBox("Clone 测试")
        clone_test_layout = QVBoxLayout(clone_test_group)

        clone_url_layout = QHBoxLayout()
        clone_url_layout.addWidget(QLabel("测试仓库 URL:"))
        self.clone_test_url_edit = QLineEdit()
        self.clone_test_url_edit.setText(self.config.test_repo_url)
        clone_url_layout.addWidget(self.clone_test_url_edit)
        clone_test_layout.addLayout(clone_url_layout)

        clone_buttons_layout = QHBoxLayout()
        self.test_clone_btn = QPushButton("执行 Clone 测试")
        clone_buttons_layout.addWidget(self.test_clone_btn)

        self.clone_progress = QProgressBar()
        self.clone_progress.setRange(0, 0)
        self.clone_progress.setVisible(False)
        clone_buttons_layout.addWidget(self.clone_progress)
        clone_buttons_layout.addStretch()

        clone_test_layout.addLayout(clone_buttons_layout)

        clone_result_layout = QHBoxLayout()
        self.clone_result_label = QLabel("结果: 未测试")
        clone_result_layout.addWidget(self.clone_result_label)

        self.clone_duration_label = QLabel("耗时: -- ms")
        clone_result_layout.addWidget(self.clone_duration_label)
        clone_result_layout.addStretch()

        clone_test_layout.addLayout(clone_result_layout)

        layout.addWidget(clone_test_group)

        push_test_group = QGroupBox("Push 测试 (需要有权限的仓库)")
        push_test_layout = QVBoxLayout(push_test_group)

        push_repo_layout = QHBoxLayout()
        push_repo_layout.addWidget(QLabel("本地仓库路径:"))
        self.push_test_path_edit = QLineEdit()
        self.push_test_path_edit.setPlaceholderText("选择一个有写入权限的本地Git仓库")
        push_repo_layout.addWidget(self.push_test_path_edit)
        self.browse_repo_btn = QPushButton("浏览...")
        push_repo_layout.addWidget(self.browse_repo_btn)
        push_test_layout.addLayout(push_repo_layout)

        push_buttons_layout = QHBoxLayout()
        self.test_push_btn = QPushButton("执行 Push 测试")
        push_buttons_layout.addWidget(self.test_push_btn)

        self.push_progress = QProgressBar()
        self.push_progress.setRange(0, 0)
        self.push_progress.setVisible(False)
        push_buttons_layout.addWidget(self.push_progress)
        push_buttons_layout.addStretch()

        push_test_layout.addLayout(push_buttons_layout)

        push_result_layout = QHBoxLayout()
        self.push_result_label = QLabel("结果: 未测试")
        push_result_layout.addWidget(self.push_result_label)

        self.push_duration_label = QLabel("耗时: -- ms")
        push_result_layout.addWidget(self.push_duration_label)
        push_result_layout.addStretch()

        push_test_layout.addLayout(push_result_layout)

        layout.addWidget(push_test_group)

        self.git_log_text = QTextEdit()
        self.git_log_text.setReadOnly(True)
        self.git_log_text.setPlaceholderText("Git 操作日志...")
        layout.addWidget(self.git_log_text)

        return widget

    def create_diagnosis_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        diagnosis_control_group = QGroupBox("诊断控制")
        diagnosis_control_layout = QHBoxLayout(diagnosis_control_group)

        self.run_diagnosis_btn = QPushButton("运行完整诊断")
        self.run_diagnosis_btn.setMinimumHeight(40)
        diagnosis_control_layout.addWidget(self.run_diagnosis_btn)

        self.diagnosis_progress = QProgressBar()
        self.diagnosis_progress.setRange(0, 0)
        self.diagnosis_progress.setVisible(False)
        diagnosis_control_layout.addWidget(self.diagnosis_progress)

        diagnosis_control_layout.addStretch()
        layout.addWidget(diagnosis_control_group)

        diagnosis_overview_group = QGroupBox("诊断概览")
        diagnosis_overview_layout = QVBoxLayout(diagnosis_overview_group)

        self.diagnosis_overall_label = QLabel("整体状态: 未诊断")
        self.diagnosis_overall_label.setFont(QFont("Arial", 14, QFont.Bold))
        diagnosis_overview_layout.addWidget(self.diagnosis_overall_label)

        self.diagnosis_summary_label = QLabel("摘要: --")
        diagnosis_overview_layout.addWidget(self.diagnosis_summary_label)

        layout.addWidget(diagnosis_overview_group)

        diagnosis_results_group = QGroupBox("详细诊断结果")
        diagnosis_results_layout = QVBoxLayout(diagnosis_results_group)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.diagnosis_results_container = QWidget()
        self.diagnosis_results_layout = QVBoxLayout(self.diagnosis_results_container)
        self.diagnosis_results_layout.addStretch()

        scroll.setWidget(self.diagnosis_results_container)
        diagnosis_results_layout.addWidget(scroll)

        layout.addWidget(diagnosis_results_group)

        suggestions_group = QGroupBox("修复建议")
        suggestions_layout = QVBoxLayout(suggestions_group)

        self.suggestions_text = QTextEdit()
        self.suggestions_text.setReadOnly(True)
        self.suggestions_text.setPlaceholderText("运行诊断后将显示修复建议...")
        suggestions_layout.addWidget(self.suggestions_text)

        layout.addWidget(suggestions_group)

        return widget

    def create_settings_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        general_group = QGroupBox("常规设置")
        general_layout = QFormLayout(general_group)

        self.auto_check_check = QCheckBox("启用自动检测")
        self.auto_check_check.setChecked(self.config.auto_check_interval > 0)
        general_layout.addRow(self.auto_check_check)

        interval_layout = QHBoxLayout()
        self.auto_check_interval_edit = QLineEdit()
        self.auto_check_interval_edit.setMaximumWidth(100)
        default_value = self.config.auto_check_interval if self.config.auto_check_interval > 0 else 30
        self.auto_check_interval_edit.setText(str(default_value))
        self.auto_check_interval_edit.setPlaceholderText("秒")
        interval_layout.addWidget(self.auto_check_interval_edit)
        interval_layout.addWidget(QLabel("秒"))
        interval_layout.addStretch()
        general_layout.addRow("自动检测间隔:", interval_layout)

        layout.addWidget(general_group)

        urls_group = QGroupBox("检测地址设置")
        urls_layout = QFormLayout(urls_group)

        self.github_url_edit = QLineEdit()
        self.github_url_edit.setText(self.config.github_check_url)
        urls_layout.addRow("GitHub 主页:", self.github_url_edit)

        self.github_api_url_edit = QLineEdit()
        self.github_api_url_edit.setText(self.config.github_api_url)
        urls_layout.addRow("GitHub API:", self.github_api_url_edit)

        self.ping_host_edit = QLineEdit()
        self.ping_host_edit.setText(self.config.ping_host)
        urls_layout.addRow("Ping 检测主机:", self.ping_host_edit)

        self.test_repo_edit = QLineEdit()
        self.test_repo_edit.setText(self.config.test_repo_url)
        urls_layout.addRow("测试仓库 URL:", self.test_repo_edit)

        layout.addWidget(urls_group)

        settings_buttons_layout = QHBoxLayout()
        self.save_settings_btn = QPushButton("保存设置")
        settings_buttons_layout.addWidget(self.save_settings_btn)

        self.reset_settings_btn = QPushButton("恢复默认设置")
        settings_buttons_layout.addWidget(self.reset_settings_btn)
        settings_buttons_layout.addStretch()

        layout.addLayout(settings_buttons_layout)

        layout.addStretch()

        return widget

    def setup_connections(self):
        self.check_network_btn.clicked.connect(self.check_network)
        self.check_github_btn.clicked.connect(self.check_github)
        self.clear_log_btn.clicked.connect(lambda: self.status_log_text.clear())

        self.preset_combo.currentIndexChanged.connect(self.on_preset_changed)
        self.apply_preset_btn.clicked.connect(self.apply_preset)
        self.save_proxy_btn.clicked.connect(self.save_proxy_settings)
        self.test_proxy_btn.clicked.connect(self.test_proxy_connection)
        self.apply_to_git_btn.clicked.connect(self.apply_proxy_to_git)
        self.clear_git_proxy_btn.clicked.connect(self.clear_git_proxy)

        self.check_git_btn.clicked.connect(self.check_git_installation)
        self.test_clone_btn.clicked.connect(self.test_clone)
        self.test_push_btn.clicked.connect(self.test_push)
        self.browse_repo_btn.clicked.connect(self.browse_repo_folder)

        self.run_diagnosis_btn.clicked.connect(self.run_diagnosis)

        self.save_settings_btn.clicked.connect(self.save_settings)
        self.reset_settings_btn.clicked.connect(self.reset_settings)

        self.check_git_installation()

    def log_status(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_log_text.append(f"[{timestamp}] {message}")
        scrollbar = self.status_log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def log_proxy(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.proxy_log_text.append(f"[{timestamp}] {message}")

    def log_git(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.git_log_text.append(f"[{timestamp}] {message}")

    def check_network(self):
        self.log_status("正在检测网络状态...")
        self.check_network_btn.setEnabled(False)

        def check():
            try:
                status = self.network_monitor.get_network_status()
                self.signals.network_status.emit(status)
            except Exception as e:
                self.signals.error.emit(str(e))

        import threading
        threading.Thread(target=check, daemon=True).start()

    def on_network_status(self, status: NetworkStatus):
        self.check_network_btn.setEnabled(True)

        if status.is_connected:
            self.network_status_label.setText("网络状态: 已连接")
            self.network_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.network_status_label.setText("网络状态: 未连接")
            self.network_status_label.setStyleSheet("color: red; font-weight: bold;")

        if status.latency_ms is not None:
            self.network_latency_label.setText(f"延迟: {status.latency_ms:.1f} ms")
            if status.latency_ms < 100:
                self.network_latency_label.setStyleSheet("color: green;")
            elif status.latency_ms < 300:
                self.network_latency_label.setStyleSheet("color: orange;")
            else:
                self.network_latency_label.setStyleSheet("color: red;")
        else:
            self.network_latency_label.setText("延迟: -- ms")

        self.network_packet_loss_label.setText(f"丢包率: {status.packet_loss:.1f}%")
        if status.packet_loss == 0:
            self.network_packet_loss_label.setStyleSheet("color: green;")
        elif status.packet_loss < 20:
            self.network_packet_loss_label.setStyleSheet("color: orange;")
        else:
            self.network_packet_loss_label.setStyleSheet("color: red;")

        self.log_status(f"网络检测完成 - 连接: {'是' if status.is_connected else '否'}, "
                        f"延迟: {status.latency_ms or '--'} ms, "
                        f"丢包率: {status.packet_loss:.1f}%")

    def check_github(self):
        self.log_status("正在检测 GitHub 连接...")
        self.check_github_btn.setEnabled(False)

        def check():
            try:
                status = self.github_checker.check_all()
                self.signals.github_status.emit(status)
            except Exception as e:
                self.signals.error.emit(str(e))

        import threading
        threading.Thread(target=check, daemon=True).start()

    def on_github_status(self, status: GitHubStatus):
        self.check_github_btn.setEnabled(True)

        health_colors = {
            "excellent": ("优秀", "green"),
            "good": ("良好", "darkgreen"),
            "poor": ("较差", "orange"),
            "critical": ("严重", "red"),
            "unknown": ("未知", "gray")
        }

        health_text, health_color = health_colors.get(status.overall_health, ("未知", "gray"))

        if status.is_connected:
            self.github_status_label.setText("GitHub状态: 可访问")
            self.github_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.github_status_label.setText("GitHub状态: 无法访问")
            self.github_status_label.setStyleSheet("color: red; font-weight: bold;")

        self.github_health_label.setText(f"健康状况: {health_text}")
        self.github_health_label.setStyleSheet(f"color: {health_color}; font-weight: bold;")

        if status.dns_status:
            dns_success = status.dns_status.get('success', False)
            self.dns_status_label.setText(f"状态: {'成功' if dns_success else '失败'}")
            self.dns_status_label.setStyleSheet(f"color: {'green' if dns_success else 'red'};")

        if status.ping_status:
            ping_success = status.ping_status.get('success', False)
            self.ping_status_label.setText(f"状态: {'成功' if ping_success else '失败'}")
            self.ping_status_label.setStyleSheet(f"color: {'green' if ping_success else 'red'};")

            latency = status.ping_status.get('latency_ms')
            if latency is not None:
                self.ping_latency_label.setText(f"延迟: {latency:.1f} ms")
            else:
                self.ping_latency_label.setText("延迟: -- ms")

        if status.web_status:
            web_success = status.web_status.get('success', False)
            self.web_status_label.setText(f"状态: {'成功' if web_success else '失败'}")
            self.web_status_label.setStyleSheet(f"color: {'green' if web_success else 'red'};")

            response = status.web_status.get('response_time_ms')
            if response is not None:
                self.web_response_label.setText(f"响应: {response:.1f} ms")
            else:
                self.web_response_label.setText("响应: -- ms")

        if status.api_status:
            api_success = status.api_status.get('success', False)
            self.api_status_label.setText(f"状态: {'成功' if api_success else '失败'}")
            self.api_status_label.setStyleSheet(f"color: {'green' if api_success else 'red'};")

            response = status.api_status.get('response_time_ms')
            if response is not None:
                self.api_response_label.setText(f"响应: {response:.1f} ms")
            else:
                self.api_response_label.setText("响应: -- ms")

        self.log_status(f"GitHub检测完成 - 可访问: {'是' if status.is_connected else '否'}, "
                        f"健康状况: {health_text}")

    def check_git_installation(self):
        self.log_git("正在检测 Git 安装...")

        def check():
            result = self.git_operations.check_git_installed()
            self.signals.git_result.emit(('git_check', result))

        import threading
        threading.Thread(target=check, daemon=True).start()

    def on_git_result(self, data):
        operation, result = data

        if operation == 'git_check':
            if result.get('installed'):
                self.git_status_label.setText("Git 状态: 已安装")
                self.git_status_label.setStyleSheet("color: green; font-weight: bold;")
                self.git_version_label.setText(f"版本: {result.get('version', '未知')}")
                self.log_git(f"Git 已安装: {result.get('version', '未知')}")
            else:
                self.git_status_label.setText("Git 状态: 未安装")
                self.git_status_label.setStyleSheet("color: red; font-weight: bold;")
                self.git_version_label.setText("版本: --")
                self.log_git(f"Git 未安装: {result.get('error', '未知错误')}")

        elif operation == 'clone':
            self.clone_progress.setVisible(False)
            self.test_clone_btn.setEnabled(True)

            if result.success:
                self.clone_result_label.setText("结果: 成功")
                self.clone_result_label.setStyleSheet("color: green; font-weight: bold;")
                self.log_git(f"Clone 测试成功，耗时: {result.duration_ms:.1f} ms")
            else:
                self.clone_result_label.setText("结果: 失败")
                self.clone_result_label.setStyleSheet("color: red; font-weight: bold;")
                self.log_git(f"Clone 测试失败: {result.error_message}")

            if result.duration_ms is not None:
                self.clone_duration_label.setText(f"耗时: {result.duration_ms:.1f} ms")
            else:
                self.clone_duration_label.setText("耗时: -- ms")

        elif operation == 'push':
            self.push_progress.setVisible(False)
            self.test_push_btn.setEnabled(True)

            if result.success:
                self.push_result_label.setText("结果: 成功")
                self.push_result_label.setStyleSheet("color: green; font-weight: bold;")
                self.log_git(f"Push 测试成功，耗时: {result.duration_ms:.1f} ms")
            else:
                self.push_result_label.setText("结果: 失败")
                self.push_result_label.setStyleSheet("color: red; font-weight: bold;")
                self.log_git(f"Push 测试失败: {result.error_message}")

            if result.duration_ms is not None:
                self.push_duration_label.setText(f"耗时: {result.duration_ms:.1f} ms")
            else:
                self.push_duration_label.setText("耗时: -- ms")

    def test_clone(self):
        repo_url = self.clone_test_url_edit.text().strip()
        if not repo_url:
            QMessageBox.warning(self, "警告", "请输入测试仓库 URL")
            return

        self.log_git(f"开始 Clone 测试: {repo_url}")
        self.test_clone_btn.setEnabled(False)
        self.clone_progress.setVisible(True)

        def test():
            self.git_operations.test_repo_url = repo_url
            result = self.git_operations.test_clone()
            self.signals.git_result.emit(('clone', result))

        import threading
        threading.Thread(target=test, daemon=True).start()

    def browse_repo_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "选择本地Git仓库",
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        if folder:
            self.push_test_path_edit.setText(folder)
            self.log_git(f"已选择仓库路径: {folder}")

    def is_valid_git_repo(self, path: str) -> bool:
        if not path or not os.path.exists(path):
            return False
        git_dir = os.path.join(path, '.git')
        return os.path.isdir(git_dir)

    def test_push(self):
        repo_path = self.push_test_path_edit.text().strip()
        if not repo_path:
            QMessageBox.warning(self, "警告", "请输入本地仓库路径")
            return

        if not os.path.exists(repo_path):
            QMessageBox.warning(self, "警告", "仓库路径不存在")
            return

        if not self.is_valid_git_repo(repo_path):
            QMessageBox.warning(
                self,
                "警告",
                f"所选路径不是有效的Git仓库:\n{repo_path}\n\n"
                "请确保路径指向包含 .git 文件夹的Git仓库根目录。"
            )
            self.log_git(f"无效的Git仓库: {repo_path} (未找到 .git 目录)")
            return

        self.log_git(f"开始 Push 测试: {repo_path}")
        self.test_push_btn.setEnabled(False)
        self.push_progress.setVisible(True)

        def test():
            result = self.git_operations.test_push(repo_path)
            self.signals.git_result.emit(('push', result))

        import threading
        threading.Thread(target=test, daemon=True).start()

    def on_preset_changed(self, index):
        pass

    def apply_preset(self):
        preset_data = self.preset_combo.currentData()
        if preset_data:
            self.http_proxy_edit.setText(preset_data)
            self.https_proxy_edit.setText(preset_data)
            self.log_proxy(f"已应用预设: {self.preset_combo.currentText()}")

    def save_proxy_settings(self):
        enabled = self.enable_proxy_check.isChecked()
        http_proxy = self.http_proxy_edit.text().strip() or None
        https_proxy = self.https_proxy_edit.text().strip() or None
        no_proxy = self.no_proxy_edit.text().strip() or None

        self.config_manager.update_proxy(
            enabled=enabled,
            http_proxy=http_proxy,
            https_proxy=https_proxy,
            no_proxy=no_proxy
        )

        proxy_dict = self.config_manager.get_proxy_dict()
        self.github_checker.set_proxy(proxy_dict)
        self.git_operations.set_proxy(proxy_dict)
        self.network_diagnosis.set_proxy(proxy_dict)

        self.log_proxy("代理设置已保存")
        QMessageBox.information(self, "成功", "代理设置已保存")

    def test_proxy_connection(self):
        enabled = self.enable_proxy_check.isChecked()
        if not enabled:
            QMessageBox.information(self, "提示", "代理未启用，请先启用代理")
            return

        http_proxy = self.http_proxy_edit.text().strip()
        https_proxy = self.https_proxy_edit.text().strip()

        if not http_proxy and not https_proxy:
            QMessageBox.warning(self, "警告", "请配置代理地址")
            return

        self.log_proxy("正在测试代理连接...")
        self.test_proxy_btn.setEnabled(False)

        def test():
            try:
                import requests
                proxy_dict = {}
                if http_proxy:
                    proxy_dict['http'] = http_proxy
                if https_proxy:
                    proxy_dict['https'] = https_proxy

                response = requests.get(
                    'https://github.com',
                    proxies=proxy_dict,
                    timeout=15,
                    headers={'User-Agent': 'GitConnectionManager/1.0'}
                )

                if response.status_code == 200:
                    self.signals.error.emit("代理连接成功！")
                    self.log_proxy("代理连接测试成功")
                else:
                    self.signals.error.emit(f"代理返回状态码: {response.status_code}")
                    self.log_proxy(f"代理连接测试返回状态码: {response.status_code}")

            except Exception as e:
                self.signals.error.emit(f"代理连接失败: {e}")
                self.log_proxy(f"代理连接测试失败: {e}")
            finally:
                self.test_proxy_btn.setEnabled(True)

        import threading
        threading.Thread(target=test, daemon=True).start()

    def apply_proxy_to_git(self):
        enabled = self.enable_proxy_check.isChecked()
        http_proxy = self.http_proxy_edit.text().strip()
        https_proxy = self.https_proxy_edit.text().strip()

        try:
            import subprocess

            if enabled and (http_proxy or https_proxy):
                if http_proxy:
                    subprocess.run(
                        ['git', 'config', '--global', 'http.proxy', http_proxy],
                        check=True,
                        capture_output=True
                    )
                    self.log_proxy(f"已设置 Git HTTP 代理: {http_proxy}")

                if https_proxy:
                    subprocess.run(
                        ['git', 'config', '--global', 'https.proxy', https_proxy],
                        check=True,
                        capture_output=True
                    )
                    self.log_proxy(f"已设置 Git HTTPS 代理: {https_proxy}")

                QMessageBox.information(self, "成功", "代理已应用到 Git 全局配置")
            else:
                QMessageBox.information(self, "提示", "代理未启用或未配置地址")

        except subprocess.CalledProcessError as e:
            error_msg = e.stderr.decode() if e.stderr else str(e)
            self.log_proxy(f"应用 Git 代理失败: {error_msg}")
            QMessageBox.warning(self, "错误", f"应用 Git 代理失败: {error_msg}")
        except FileNotFoundError:
            self.log_proxy("Git 未安装")
            QMessageBox.warning(self, "错误", "Git 未安装")

    def clear_git_proxy(self):
        try:
            import subprocess

            subprocess.run(
                ['git', 'config', '--global', '--unset', 'http.proxy'],
                capture_output=True
            )
            subprocess.run(
                ['git', 'config', '--global', '--unset', 'https.proxy'],
                capture_output=True
            )

            self.log_proxy("已清除 Git 全局代理配置")
            QMessageBox.information(self, "成功", "已清除 Git 代理配置")

        except FileNotFoundError:
            self.log_proxy("Git 未安装")
            QMessageBox.warning(self, "错误", "Git 未安装")

    def run_diagnosis(self):
        self.run_diagnosis_btn.setEnabled(False)
        self.diagnosis_progress.setVisible(True)

        def diagnose():
            try:
                result = self.network_diagnosis.run_full_diagnosis()
                self.signals.diagnosis_result.emit(result)
            except Exception as e:
                self.signals.error.emit(f"诊断出错: {e}")
            finally:
                self.run_diagnosis_btn.setEnabled(True)
                self.diagnosis_progress.setVisible(False)

        import threading
        threading.Thread(target=diagnose, daemon=True).start()

    def on_diagnosis_result(self, diagnosis: FullDiagnosis):
        status_colors = {
            "good": ("良好", "green"),
            "fair": ("一般", "orange"),
            "poor": ("较差", "darkorange"),
            "critical": ("严重", "red")
        }

        status_text, status_color = status_colors.get(diagnosis.overall_status, ("未知", "gray"))

        self.diagnosis_overall_label.setText(f"整体状态: {status_text}")
        self.diagnosis_overall_label.setStyleSheet(f"color: {status_color}; font-weight: bold;")
        self.diagnosis_summary_label.setText(f"摘要: {diagnosis.summary}")

        while self.diagnosis_results_layout.count() > 1:
            item = self.diagnosis_results_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
        sorted_results = sorted(diagnosis.results, key=lambda x: severity_order.get(x.severity, 99))

        for result in sorted_results:
            result_group = QGroupBox()
            result_layout = QVBoxLayout(result_group)

            severity_colors = {
                "critical": "red",
                "high": "darkorange",
                "medium": "orange",
                "low": "blue",
                "info": "gray"
            }
            color = severity_colors.get(result.severity, "gray")

            header_layout = QHBoxLayout()
            category_label = QLabel(f"[{result.category}]")
            category_label.setStyleSheet(f"color: {color}; font-weight: bold;")
            header_layout.addWidget(category_label)

            issue_label = QLabel(result.issue)
            issue_label.setStyleSheet(f"color: {color};")
            header_layout.addWidget(issue_label)

            severity_label = QLabel(f"({result.severity})")
            severity_label.setStyleSheet(f"color: {color}; font-style: italic;")
            header_layout.addWidget(severity_label)

            header_layout.addStretch()
            result_layout.addLayout(header_layout)

            suggestion_label = QLabel(f"建议: {result.suggestion}")
            suggestion_label.setWordWrap(True)
            result_layout.addWidget(suggestion_label)

            if result.details:
                details_text = QTextEdit()
                details_text.setReadOnly(True)
                details_text.setPlainText(str(result.details))
                details_text.setMaximumHeight(60)
                result_layout.addWidget(details_text)

            self.diagnosis_results_layout.insertWidget(self.diagnosis_results_layout.count() - 1, result_group)

        suggestions = self.network_diagnosis.get_quick_suggestions(diagnosis)
        if suggestions:
            self.suggestions_text.setPlainText("\n\n".join(suggestions))
        else:
            self.suggestions_text.setPlainText("未发现需要修复的问题，网络连接正常。")

    def save_settings(self):
        auto_check = self.auto_check_check.isChecked()

        interval_text = self.auto_check_interval_edit.text().strip()
        interval = 0

        if auto_check:
            try:
                interval = int(interval_text)
                if interval < 5:
                    QMessageBox.warning(self, "警告", "自动检测间隔不能小于5秒")
                    return
                if interval > 300:
                    QMessageBox.warning(self, "警告", "自动检测间隔不能大于300秒")
                    return
            except ValueError:
                QMessageBox.warning(self, "警告", "请输入有效的数字作为自动检测间隔")
                return

        self.config_manager.update_config(
            auto_check_interval=interval,
            github_check_url=self.github_url_edit.text().strip(),
            github_api_url=self.github_api_url_edit.text().strip(),
            ping_host=self.ping_host_edit.text().strip(),
            test_repo_url=self.test_repo_edit.text().strip()
        )

        self.network_monitor.ping_host = self.ping_host_edit.text().strip()
        self.github_checker.github_url = self.github_url_edit.text().strip()
        self.github_checker.github_api_url = self.github_api_url_edit.text().strip()
        self.git_operations.test_repo_url = self.test_repo_edit.text().strip()

        if auto_check and interval > 0:
            self.start_auto_check()
        else:
            self.stop_auto_check()

        QMessageBox.information(self, "成功", "设置已保存")

    def reset_settings(self):
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要恢复所有默认设置吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.config_manager.reset_to_defaults()
            self.config = self.config_manager.config

            self.auto_check_check.setChecked(self.config.auto_check_interval > 0)
            default_value = self.config.auto_check_interval if self.config.auto_check_interval > 0 else 30
            self.auto_check_interval_edit.setText(str(default_value))

            self.github_url_edit.setText(self.config.github_check_url)
            self.github_api_url_edit.setText(self.config.github_api_url)
            self.ping_host_edit.setText(self.config.ping_host)
            self.test_repo_edit.setText(self.config.test_repo_url)

            self.enable_proxy_check.setChecked(self.config.proxy.enabled)
            self.http_proxy_edit.setText(self.config.proxy.http_proxy or "")
            self.https_proxy_edit.setText(self.config.proxy.https_proxy or "")
            self.no_proxy_edit.setText(self.config.proxy.no_proxy or "")

            QMessageBox.information(self, "成功", "已恢复默认设置")

    def start_auto_check(self):
        interval = self.config.auto_check_interval * 1000
        if interval > 0:
            self.network_timer.start(interval)
            self.github_timer.start(interval)
            self.statusBar().showMessage(f"自动检测已启用 (间隔: {self.config.auto_check_interval} 秒)")

    def stop_auto_check(self):
        self.network_timer.stop()
        self.github_timer.stop()
        self.statusBar().showMessage("自动检测已禁用")

    def show_error(self, message: str):
        QMessageBox.warning(self, "提示", message)

    def closeEvent(self, event):
        self.network_timer.stop()
        self.github_timer.stop()
        self.git_operations.cleanup_temp_dirs()
        event.accept()


def main():
    app = QApplication(sys.argv)

    app.setStyle('Fusion')

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(245, 245, 245))
    palette.setColor(QPalette.WindowText, Qt.black)
    palette.setColor(QPalette.Base, Qt.white)
    palette.setColor(QPalette.Text, Qt.black)
    palette.setColor(QPalette.Button, QColor(240, 240, 240))
    palette.setColor(QPalette.ButtonText, Qt.black)
    palette.setColor(QPalette.Highlight, QColor(0, 120, 212))
    palette.setColor(QPalette.HighlightedText, Qt.white)
    app.setPalette(palette)

    window = MainWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
