# knote

**终端知识库 + LLM 助手**（Python + [Textual](https://textual.textualize.io/)）

knote 是一个 Obsidian 风格的双向链接知识库：笔记以 Markdown 存储，支持 `[[wikilink]]` 书写与自动补全，右侧栏实时展示出链与反向链接，并附标签与 YAML 元数据。内置 BM25 全文检索、命令面板与 Vim 式键位，全键盘可操作。对话采用检索增强生成（RAG）：自动召回相关笔记并标注引用，支持 `@` 手动引用、回复存为笔记。每个界面操作均有对应 CLI 子命令，便于脚本化与集成。

## 功能

- **知识库**：Markdown 笔记的创建 / 编辑 / 重命名 / 删除（回收站）/ 排序
- **双向链接**：`[[wikilink]]` 书写与补全、出链 / 入链（反向链接）展示（右栏）、一键"链接先行"创建悬空笔记、跳转历史、Peek 预览
- **标签与元数据**：`#tag`、YAML frontmatter、右栏元数据卡片
- **检索**：全库 BM25 全文检索（CJK 感知分词）
- **LLM 对话**：多轮会话、自动检索（RAG）+ `@` 手动引用、引用标注、回复存为笔记、`@`/`C-Y` 回流
- **命令面板**：`:` 模糊匹配「命令 + 笔记 + 标签」
- **TUI 内设置**：`:set` 或顶栏「设置」配置 LLM，写回 `~/.config/knote/config.toml` 并热重载
- **CLI 等价物**：`new / search / backlinks / reindex / list`

## 安装

要求 Python ≥ 3.11，推荐使用 [uv](https://docs.astral.sh/uv/)：

```powershell
uv sync
```

（等价地可用 `pip install -e .`，依赖 `textual httpx pyyaml markdown-it-py`。）

## 运行

```powershell
# 打开演示 Vault（含 6 篇互相链接的示例笔记）
.venv\Scripts\python -m knote --vault demo-vault

# 或使用已安装的命令
.venv\Scripts\knote.exe --vault demo-vault

# 不指定 --vault 时默认使用 ~/knote-vault（或环境变量 KNOTE_VAULT）
```

## 快捷键

### 全局
| 键 | 功能 |
|---|---|
| `Ctrl+P` / `:` | 命令面板 |
| `Ctrl+L` | 进入/退出对话视图 |
| `Ctrl+B` / `Ctrl+O` | 折叠/展开导航栏 / 上下文栏 |
| `F1` | 帮助速查 |
| `Ctrl+Q` | 退出 |

> 顶栏右上角的「笔记 / 对话 / 设置 / 帮助 / ✕」均可鼠标点击（✕ 为红色退出）。

### NORMAL（浏览/导航）
| 键 | 功能 |
|---|---|
| `j k h l` / 方向键 | 移动 |
| `Enter` | 打开笔记 / 跳转 / 进入编辑 |
| `i` `a` | 进入编辑 |
| `Backspace` / `Shift+Backspace` | 跳转历史后退 / 前进 |
| `Tab` / `Shift+Tab` | 面板焦点切换 |
| `n` `d` `r` `t` `y` | 新建 / 删除 / 重命名 / 标签 / 复制链接 |
| `c` | 以当前笔记为引用进入对话 |
| `/` | 搜索（打开匹配笔记） |
| `Alt+Enter` | Peek 预览 |

### INSERT（编辑）
| 键 | 功能 |
|---|---|
| `Esc` | 保存并返回 NORMAL |
| `Ctrl+S` | 仅保存 |
| `[[` | 触发 wikilink 补全（含一键创建） |

### CHAT（对话）
| 键 | 功能 |
|---|---|
| `Enter` / `Shift+Enter` | 发送 / 换行 |
| `@` | 手动引用笔记（强制注入本轮） |
| `Ctrl+R` | 检索详情 |
| `Ctrl+Y` | 最近回复存为笔记 |
| `Ctrl+N` | 新会话 |
| `Esc` | 返回笔记（会话保留） |

## LLM 配置

对话默认走 OpenAI 兼容接口。未配置时进入对话会显示离线提示，其余功能不受影响。

**可在 TUI 内设置**：按 `:` 输入 `set`（或点顶栏「设置」），保存后写入 `~/.config/knote/config.toml` 并热重载，无需重启。

配置优先级：配置文件（库级 > 全局）> 环境变量 > 默认值。

```toml
[llm]
provider = "openai"          # 任意 OpenAI 兼容服务
model = "gpt-4o-mini"
base_url = "https://api.openai.com/v1"   # 可选，覆盖默认
api_key = "sk-..."            # 或设环境变量 KNOTE_API_KEY
auto_retrieve = true
top_k = 5
scope = "vault"               # vault / dir / tag
```

## CLI

```powershell
.venv\Scripts\knote.exe new "ml/强化学习.md" --vault demo-vault
.venv\Scripts\knote.exe search "梯度下降" --vault demo-vault
.venv\Scripts\knote.exe backlinks "机器学习笔记" --vault demo-vault
.venv\Scripts\knote.exe reindex --vault demo-vault
.venv\Scripts\knote.exe list --vault demo-vault
```

## 项目结构

```
knote/
  app.py            # Textual App：模式状态机、键位、命令分发
  config.py         # 配置加载（全局 + 库级覆盖）
  vault.py          # Vault：笔记 CRUD、目录树、回收站、跳转历史
  note.py           # 笔记模型：frontmatter / wikilink / 标签解析
  wikilinks.py      # 双向链接索引（出链 / 入链 / 别名解析）
  search.py         # BM25 全文检索（CJK 分词）
  chat.py           # 会话管理 + RAG 管线
  llm.py            # OpenAI 兼容流式客户端
  commands.py       # 命令注册表
  ui/               # Textual 界面（三栏 / 对话 / 设置 / 浮层）
scripts/            # 冒烟测试
demo-vault/         # 演示知识库
```

## 测试

```powershell
.venv\Scripts\python scripts/smoke.py            # 领域层
.venv\Scripts\python scripts/smoke_chat.py       # 对话层（离线）
.venv\Scripts\python scripts/smoke_ui.py         # UI 主流程（headless）
.venv\Scripts\python scripts/smoke_acceptance.py # 附录 B 七步验收
.venv\Scripts\python scripts/smoke_p1.py         # P1：设置 / 标签点击
```

## 已知边界（尚未实现）

- 标签聚合列表、frontmatter 结构化编辑、会话列表 —— 当前为占位提示
- 笔记内搜索高亮、外部文件变更监听（watchdog）

## License

MIT
