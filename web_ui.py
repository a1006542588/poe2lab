"""兼容桌面启动器和版本更新包。"""
from desktop.app import main


if __name__ == "__main__":
    raise SystemExit(main())
