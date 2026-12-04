# git-branch-fuzzy.plugin.zsh
#
# Substring (fuzzy) branch completion for git subcommands.
# "way" -> "multiway-nlhe" works for `git switch way<Tab>`, even though git's
# own completion only matches branch names by prefix.
#
# Install: `source` this file after compinit, or place the directory in
# $ZSH_CUSTOM/plugins/ and list it in oh-my-zsh's plugins=(...).
#
# zstyle settings (all optional):
#   zstyle ':git-branch-fuzzy:' commands switch checkout branch merge rebase reset cherry-pick
#   zstyle ':git-branch-fuzzy:' remote-style full    # full: origin/xxx   strip: xxx
#
# How it works: _git is wrapped. For the configured subcommands, when the
# current word is a positional argument, branches that *contain* the typed text
# are offered through compadd -U (no zsh matching). For checkout/reset, where the
# first positional may also be a path, the original _git is called as well; it
# supplies the prefix matches and paths, so the substring candidates exclude
# prefix matches to avoid listing the same branch twice.

# Load the original _git once. Guard against re-sourcing, which would
# otherwise copy this wrapper over the original and recurse forever.
if (( ! ${+functions[_git_branch_fuzzy_orig]} )); then
  autoload -Uz _git
  functions -c _git _git_branch_fuzzy_orig
fi

typeset -ga _gbf_default_commands=(switch checkout branch merge rebase reset cherry-pick)
# Subcommands that take a path after the branch; the original _git must still run for them.
typeset -ga _gbf_path_commands=(checkout reset)
# Options that consume the next word as their argument (never a branch position).
typeset -ga _gbf_arg_opts=(
  -c -C -b -B --orphan -t --track -u --set-upstream-to
  -m -M -s --strategy -X --strategy-option -x --exec -F --file --onto
)

# Print every branch name to complete: local branches, then remote branches.
# $1 is an optional git -C directory.
_gbf_branches() {
  local gitdir=$1 style r short
  local -a refs locals remotes names g
  zstyle -s ':git-branch-fuzzy:' remote-style style || style=full

  g=(git)
  [[ -n $gitdir ]] && g=(git -C "$gitdir")

  refs=( ${(f)"$($g for-each-ref --format='%(refname)' refs/heads refs/remotes 2>/dev/null)"} )
  for r in $refs; do
    case $r in
      refs/heads/*)         locals+=( ${r#refs/heads/} ) ;;
      refs/remotes/*/HEAD)  ;;                              # origin/HEAD is not a branch
      refs/remotes/*)       remotes+=( ${r#refs/remotes/} ) ;;
    esac
  done

  names=( $locals )
  for r in $remotes; do
    if [[ $style == strip ]]; then
      short=${r#*/}
      # Skip when a local branch of the same name exists.
      (( ${locals[(Ie)$short]} )) || names+=( $short )
    else
      names+=( $r )
    fi
  done
  print -rl -- ${(u)names}
}

_git() {
  local -a cmds matches all
  local -i i=2 j npos=0 skip=0 dd=0
  local gitdir= sub= cur=$words[CURRENT] prev=$words[CURRENT-1] pre=$PREFIX

  zstyle -a ':git-branch-fuzzy:' commands cmds || cmds=( $_gbf_default_commands )

  # Find the subcommand, skipping global options such as -C <dir>, -c <k=v>.
  while (( i < CURRENT )); do
    case $words[i] in
      -C)                          gitdir=$words[i+1]; (( i += 2 )) ;;
      -c|--git-dir|--work-tree|--namespace) (( i += 2 )) ;;
      -*)                          (( i += 1 )) ;;
      *)                           sub=$words[i]; break ;;
    esac
  done

  if [[ -z $sub ]] || (( ! ${cmds[(Ie)$sub]} )); then
    _git_branch_fuzzy_orig "$@"
    return
  fi

  # Options and option arguments are not branch positions.
  if [[ $cur == -* ]] || (( ${_gbf_arg_opts[(Ie)$prev]} )); then
    _git_branch_fuzzy_orig "$@"
    return
  fi

  # Count positional words between the subcommand and the cursor.
  for (( j = i + 1; j < CURRENT; j++ )); do
    if (( skip )); then
      skip=0
      continue
    fi
    case $words[j] in
      --)  dd=1; break ;;
      -*)  (( ${_gbf_arg_opts[(Ie)$words[j]]} )) && skip=1 ;;
      *)   (( npos++ )) ;;
    esac
  done

  # After "--" everything is a path.
  if (( dd )); then
    _git_branch_fuzzy_orig "$@"
    return
  fi

  # Path-taking subcommands: only the first positional is a branch.
  if (( npos > 0 )) && (( ${_gbf_path_commands[(Ie)$sub]} )); then
    _git_branch_fuzzy_orig "$@"
    return
  fi

  all=( ${(f)"$(_gbf_branches "$gitdir")"} )

  if (( ${_gbf_path_commands[(Ie)$sub]} )); then
    # Original _git provides the prefix matches and paths; add only the substring-only matches.
    # It runs first so that its prefix matches sort ahead of the substring ones.
    matches=( ${(M)all:#*${(b)pre}*} )
    matches=( ${matches:#${(b)pre}*} )
    _git_branch_fuzzy_orig "$@"
    (( $#matches )) && _wanted branches expl 'branch' compadd -U -- $matches
  else
    # Every branch that contains the typed text (prefix matches included).
    matches=( ${(M)all:#*${(b)pre}*} )
    (( $#matches )) && _wanted branches expl 'branch' compadd -U -- $matches
  fi
}
