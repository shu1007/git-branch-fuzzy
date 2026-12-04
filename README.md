# git-branch-fuzzy

zsh プラグイン。`git switch` / `checkout` / `branch` / `merge` / `rebase` / `reset` / `cherry-pick` のブランチ補完を、**途中の文字でも絞り込める**ようにします。

```
git switch way<Tab>     →  候補に multiway-nlhe が出る（fzf-tab で選択）
git checkout mu<Tab>    →  候補に multiway-nlhe, feature/mu-login が出る
```

git 標準の補完はブランチ名を**先頭一致**でしか絞らないため、`way` と入れても候補が 0 件になります。このプラグインは、git の補完関数 `_git` をラップして、部分一致のブランチを追加候補として渡します。

## 動作確認した環境

| ソフトウェア | バージョン |
|---|---|
| macOS (Darwin) | 24.6 |
| zsh | 5.9 |
| git | 2.56.0 (Homebrew) |
| fzf | 0.75.0 |
| fzf-tab | commit `24105b1`（oh-my-zsh の custom plugin） |
| oh-my-zsh | 導入済みのもの |

git の補完（`_git` と `git-completion.bash`）はバージョンによって挙動が変わる可能性があります。上の環境以外では `test/run_tests.py` で確認してください。

## 導入

### 方法 1: source で読み込む

`~/.zshrc` の、**compinit の後**（oh-my-zsh を使う場合は `source $ZSH/oh-my-zsh.sh` の後）に追加します。

```zsh
source /path/to/git-branch-fzf/git-branch-fuzzy.plugin.zsh
```

### 方法 2: oh-my-zsh のプラグインとして読み込む

```sh
git clone <このリポジトリ> "${ZSH_CUSTOM:-$ZSH/custom}/plugins/git-branch-fuzzy"
```

ディレクトリ名とプラグインファイル名は `git-branch-fuzzy` / `git-branch-fuzzy.plugin.zsh` に揃えてください（oh-my-zsh はこの名前で読み込みます）。その後 `~/.zshrc` の `plugins=(...)` に追加します。

```zsh
plugins=(git zsh-autosuggestions zsh-syntax-highlighting fzf-tab git-branch-fuzzy)
```

## fzf-tab との関係

このプラグインは補完候補を出すだけで、候補の表示・選択は fzf-tab が担当します。動作確認はすべて fzf-tab を入れた状態で行いました（fzf-tab なしでの動作は未確認です）。読み込み順は、oh-my-zsh の `source` の後に、このプラグインを読み込む構成で確認しています。

## 設定（zstyle）

どちらも省略可能です。`source` の前後どちらで書いても構いません（補完時に読まれます）。

```zsh
# 対象のサブコマンド（既定: switch checkout branch merge rebase reset cherry-pick）
zstyle ':git-branch-fuzzy:' commands switch checkout branch

# リモートブランチの表示形式
#   full（既定）: origin/xxx
#   strip       : xxx（同名のローカルブランチがあれば省く）
zstyle ':git-branch-fuzzy:' remote-style strip
```

## 補完の対象と除外

- **候補**: `refs/heads`（ローカル）と `refs/remotes`（リモート）。`origin/HEAD` は除外します。
- **対象となる位置**: 対象サブコマンドの、オプションではない最初の位置引数。
  - `checkout` / `reset` は、最初の位置引数だけブランチ候補を出します。2 つ目以降はパスなので、git 標準の補完に任せます。
  - `--` より後、`-` で始まる語（オプション）は対象外で、標準の補完に任せます。
- **オプションの引数**（`-c` / `-C` / `-b` / `-B` / `--orphan` の直後など）は対象外です。これらの直後は新しいブランチ名なので、標準の補完に任せます。
- `git log --on` などの対象外のサブコマンドは、標準の補完をそのまま使います。

## 仕組み

`_git` を `_git_branch_fuzzy_orig` に退避してから、`_git` を次のように差し替えます。

1. 対象サブコマンドの位置引数なら、ブランチ名を取得します（`git for-each-ref`）。
2. 入力中の文字列を**含む**ブランチを、`compadd -U`（zsh の絞り込みを通さない）で追加します。
3. `checkout` / `reset` では、標準の `_git` も呼んで、先頭一致の候補とパスを出します。先頭一致のブランチは標準の方に任せるため、同じ候補が 2 回出ることはありません。
4. それ以外の場合は、標準の `_git` に渡します。

## テスト

```sh
python3 test/run_tests.py
```

擬似端末（`pty`）で対話的な zsh を起動し、キー入力を送って、結果のコマンドラインを確認します。テスト用のリポジトリ・bare の origin・ZDOTDIR は一時ディレクトリに作られ、終了後に削除されます。あなたの作業リポジトリや `~/.zshrc` は使いません。

必要なもの: `zsh`, `git`, `fzf`, fzf-tab（既定のパス `~/.oh-my-zsh/custom/plugins/fzf-tab`）。パスは環境変数 `FZF_TAB_DIR`, `GIT_ZSH_SITE_FUNCTIONS` で変更できます。

テストの内容:

| ケース | 期待する結果 |
|---|---|
| `git switch way` + Tab → Enter | `git switch multiway-nlhe` |
| `git checkout mu` + Tab → Enter | `git checkout multiway-nlhe` |
| `git switch `（空入力）+ Tab → Enter | 記録のみ（現状は `git switch dev`） |
| `git log --on` + Tab | `git log --oneline`（従来どおり） |

## 既知の制限

- **空入力の 2 回 Tab 問題は再現しませんでした。** 以前の試作（`~/.zshrc` 直書き）と、このプラグインのどちらでも、`git switch ` + Tab で 1 回目から fzf が開きました（fzf-tab の環境）。問題が起きる条件（端末、タイミング、zstyle の組み合わせ）が別にあるかもしれません。再現したら、その設定を教えてください。
- 大文字・小文字は区別します（zsh の標準の挙動に合わせています）。
- `git switch -c <新規名>` の新しいブランチ名は、ブランチ候補の対象外です。
- 部分一致は、入力文字列の**連続した部分文字列**として判定します（`w.y` のような飛び飛びの一致は対象外）。
- リモート候補を `strip` にすると、`origin/x` と `upstream/x` のように同名のリモートブランチは 1 つにまとめます（区別して出すことはできません）。
- `git -C <dir>` は `<dir>` のブランチを補完します。`--git-dir=...` などの指定は、補完のブランチ取得には反映しません（カレントディレクトリのリポジトリを使います）。
- `checkout` / `reset` の 2 つ目以降の引数（パス）は、標準の補完が担当します。
