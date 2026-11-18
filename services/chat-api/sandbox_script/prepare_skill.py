"""Install declarative Skill dependencies inside a disposable build container."""

from __future__ import annotations

import re
import shutil
import subprocess
import os
from pathlib import Path


SOURCE = Path("/skill")
BUILD = Path("/tmp/mogo-skill-build")
APT_NAME = re.compile(r"^[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?(?:=[a-z0-9:~+._-]+)?$")


def step_timeout() -> int:
    try:
        value = int(os.environ.get("MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT", "480"))
    except ValueError:
        value = 480
    return max(60, min(value, 1200))


def apt_packages(path: Path) -> list[str]:
    packages = [line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines()]
    packages = [name for name in packages if name]
    if len(packages) > 100 or any(not APT_NAME.fullmatch(name) for name in packages):
        raise ValueError("apt-packages.txt contains an invalid package name or too many packages")
    return packages


def run(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd, check=True, timeout=step_timeout())


def configure_apt_mirror() -> None:
    mirror = os.environ.get("MOGO_APT_MIRROR", "").strip().rstrip("/")
    if not mirror:
        return
    if not mirror.startswith("https://") or any(char.isspace() for char in mirror):
        raise ValueError("Invalid apt mirror URL")
    sources = Path("/etc/apt/sources.list.d/debian.sources")
    content = sources.read_text(encoding="utf-8")
    content = content.replace("http://deb.debian.org/debian-security", f"{mirror}/debian-security")
    content = content.replace("http://deb.debian.org/debian", f"{mirror}/debian")
    sources.write_text(content, encoding="utf-8")


def package_root() -> Path:
    """062：共享包源卷根目录（由准备容器挂载为 /offline-packages）。"""
    return Path(os.environ.get("MOGO_OFFLINE_PACKAGE_ROOT", "/offline-packages"))


def ensure_cache_dirs(root: Path) -> bool:
    """创建卷内缓存目录；卷未挂载/无权限时返回 False 并跳过离线收集。

    准备容器挂载了卷且以 root 运行（User=0:0）时必然成功；本地/无卷环境
    不可写时不应让整个依赖准备失败——离线收集是旁路能力。
    """
    try:
        for name in ("pip", "npm", "apt-archives", "apt-lists"):
            (root / name).mkdir(parents=True, exist_ok=True)
        return True
    except OSError:
        return False


def apt_cache_options(root: Path) -> list[str]:
    """062：apt .deb 缓存直落卷内 apt-archives。

    基础镜像的 docker-clean 钩子只删默认路径 /var/cache/apt/archives/*.deb，
    卷内文件不受影响；用命令行 -o 而非写 apt.conf.d——不改镜像配置、不进
    commit 层，skill 运行容器（无卷挂载）的 apt 行为保持原样。
    """
    archives = root / "apt-archives"
    (archives / "partial").mkdir(parents=True, exist_ok=True)
    # apt 以 _apt 用户向 partial 下载；卷目录须可写（与 store 的 0o777 约定一致）。
    archives.chmod(0o777)
    (archives / "partial").chmod(0o777)
    return ["-o", f"Dir::Cache::archives={archives}"]


def main() -> None:
    root = package_root()
    cache_enabled = ensure_cache_dirs(root)
    shutil.copytree(SOURCE, BUILD)
    apt_file = BUILD / "apt-packages.txt"
    if apt_file.is_file():
        packages = apt_packages(apt_file)
        if packages:
            configure_apt_mirror()
            cache_options: list[str] = []
            if cache_enabled:
                try:
                    cache_options = apt_cache_options(root)
                except OSError:
                    cache_options = []  # 离线收集是旁路，不阻断依赖安装
            run("apt-get", *cache_options, "update")
            run("apt-get", *cache_options, "install", "-y", "--no-install-recommends", *packages)
            # 062：apt lists 副本落卷（供导出复用），原目录仍删除——副本在卷内
            # 不进 commit 镜像层，镜像不膨胀；kind 'apt-lists' 被 export 识别。
            lists = Path("/var/lib/apt/lists")
            if cache_enabled:
                try:
                    if lists.is_dir():
                        for entry in lists.rglob("*"):
                            if entry.is_file() and not entry.is_symlink():
                                target = root / "apt-lists" / entry.relative_to(lists)
                                target.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(entry, target)
                except OSError:
                    pass  # 离线收集是旁路，不阻断依赖安装
            shutil.rmtree(lists, ignore_errors=True)
    requirements = BUILD / "requirements.txt"
    if requirements.is_file():
        # 062：去掉 --no-cache-dir，wheel/sdist 缓存落卷；PIP_CACHE_DIR 由
        # 准备容器环境注入（见 skill_environments.py），卷内不进镜像层。
        run("python", "-m", "pip", "install", "--timeout", "60", "--retries", "2", "-r", str(requirements), cwd=BUILD)
    package_json = BUILD / "package.json"
    if package_json.is_file():
        if not (BUILD / "package-lock.json").is_file():
            raise ValueError("A Skill with package.json must include package-lock.json")
        run("npm", "ci", "--omit=dev", "--fetch-retries=1", "--fetch-timeout=30000", "--prefix", str(BUILD))
        target = Path("/opt/mogo-skill-node-modules")
        if (BUILD / "node_modules").is_dir():
            shutil.move(str(BUILD / "node_modules"), target)
    shutil.rmtree(BUILD)


if __name__ == "__main__":
    main()
