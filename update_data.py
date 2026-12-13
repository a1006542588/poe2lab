"""兼容已安装的 systemd 数据更新任务。"""
from tools.refresh import main


if __name__ == "__main__":
    raise SystemExit(main())
