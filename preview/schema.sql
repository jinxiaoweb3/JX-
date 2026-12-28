CREATE TABLE IF NOT EXISTS jx_members(uid TEXT PRIMARY KEY,badge TEXT UNIQUE NOT NULL,invite TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS jx_codes(key TEXT PRIMARY KEY,kind TEXT NOT NULL,owner TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS jx_sessions(token TEXT PRIMARY KEY,code TEXT UNIQUE NOT NULL,uid TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS jx_news(version TEXT PRIMARY KEY,body TEXT NOT NULL,created INTEGER NOT NULL);
INSERT OR IGNORE INTO jx_news VALUES('4.5.0','新增全市场自动模拟、短周期模型对比和收益曲线。每个账号每个版本只能投票一次。手机版需前台运行，模拟结果不代表实际收益。',0);
CREATE TABLE IF NOT EXISTS jx_ballots(version TEXT,uid TEXT,value INTEGER CHECK(value IN (-1,1)),PRIMARY KEY(version,uid));
CREATE TABLE IF NOT EXISTS jx_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,version TEXT,uid TEXT,body TEXT,created INTEGER);
CREATE INDEX IF NOT EXISTS jx_comment_idx ON jx_messages(version,id);
CREATE TABLE IF NOT EXISTS jx_hearts(id INTEGER,uid TEXT,PRIMARY KEY(id,uid));
CREATE TABLE `jx_media` (
	`version` text PRIMARY KEY NOT NULL,
	`image` text NOT NULL
);

--> statement-breakpoint
INSERT OR IGNORE INTO jx_news VALUES('4.6.0','4.6 预览 · 新增大户持仓比例、潜力币筛选、图表缩放与持仓线。前台模拟支持多合约、无开仓冷却。模拟可出现负余额，结果不代表真实交易。',1);
