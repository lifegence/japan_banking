"""インストール時の処理。"""

from japan_banking.jp_bank import setup


def after_install():
	after_migrate()


def after_migrate():
	setup.create_fields()
