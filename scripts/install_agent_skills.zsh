# Source this file from the LoanSim checkout; sourcing it does not install anything.
# External skills go into the project's ignored .agents/skills directory.

_loansim_skills_project() {
  local project_dir="${1:-$PWD}"
  if [[ ! -f "$project_dir/AGENTS.md" || ! -f "$project_dir/pyproject.toml" ]]; then
    print -u2 -- "Expected a LoanSim checkout: $project_dir"
    return 1
  fi
  print -r -- "$project_dir"
}

_loansim_skill_present() {
  local skill_name="$1" project_dir="$2"
  local codex_home="${CODEX_HOME:-$HOME/.codex}"
  [[ -f "$project_dir/.agents/skills/$skill_name/SKILL.md" ||
     -f "$HOME/.agents/skills/$skill_name/SKILL.md" ||
     -f "$codex_home/skills/$skill_name/SKILL.md" ]]
}

_loansim_install_github_skill() {
  local project_dir="$1" skill_name="$2" repository="$3" source_path="$4" revision="$5"
  local installer="${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-installer/scripts/install-skill-from-github.py"
  if _loansim_skill_present "$skill_name" "$project_dir"; then
    print -r -- "Already available: $skill_name"
    return 0
  fi
  if [[ ! -f "$installer" ]]; then
    print -u2 -- "Codex skill installer is missing: $installer"
    return 1
  fi
  python3 "$installer" --repo "$repository" --path "$source_path" \
    --ref "$revision" --dest "$project_dir/.agents/skills"
}

loansim_skills_status() {
  emulate -L zsh
  local project_dir codex_home skill_name
  project_dir="$(_loansim_skills_project "${1:-$PWD}")" || return 1
  codex_home="${CODEX_HOME:-$HOME/.codex}"
  for skill_name in graphify financial-model-review writing-plans \
      systematic-debugging test-driven-development verification-before-completion \
      financial-validation release-check break-ui ui-ux-pro-max; do
    if _loansim_skill_present "$skill_name" "$project_dir"; then
      print -r -- "available  $skill_name"
    else
      print -r -- "missing    $skill_name"
    fi
  done
  if [[ -d "$codex_home/plugins/cache/openai-curated-remote/visualize" ]]; then
    print -r -- "available  visualize (Codex plugin)"
  else
    print -r -- "check Codex plugin catalog for visualize"
  fi
}

loansim_skills_install_core() {
  emulate -L zsh
  local project_dir skill_name graphify_bin
  project_dir="$(_loansim_skills_project "${1:-$PWD}")" || return 1

  # These three reviewed LoanSim skills belong to the repository itself.
  for skill_name in financial-model-review financial-validation release-check; do
    if [[ ! -f "$project_dir/.agents/skills/$skill_name/SKILL.md" ]]; then
      print -u2 -- "Repository skill is missing: $skill_name"
      return 1
    fi
  done

  if ! _loansim_skill_present graphify "$project_dir"; then
    graphify_bin="$(command -v graphify)"
    if [[ -z "$graphify_bin" ]]; then
      if ! command -v uv >/dev/null; then
        print -u2 -- "Install uv before installing Graphify."
        return 1
      fi
      uv tool install graphifyy || return 1
      graphify_bin="$(command -v graphify)"
      [[ -n "$graphify_bin" ]] || graphify_bin="$HOME/.local/bin/graphify"
    fi
    if [[ ! -x "$graphify_bin" ]]; then
      print -u2 -- "Graphify CLI was installed but is not on PATH."
      return 1
    fi
    "$graphify_bin" install --platform codex || return 1
  else
    print -r -- "Already available: graphify"
  fi

  # Imported Superpowers workflows remain local and unreviewed under AGENTS.md.
  for skill_name in writing-plans systematic-debugging test-driven-development \
      verification-before-completion; do
    _loansim_install_github_skill "$project_dir" "$skill_name" obra/superpowers \
      "skills/$skill_name" 522986dabe61efd8bee711a6ffe30df679cf6195 || return 1
  done

  print -r -- "visualize is managed by the Codex plugin catalog; no duplicate copy is installed."
}

loansim_skills_install_ui_optional() {
  emulate -L zsh
  local project_dir
  project_dir="$(_loansim_skills_project "${1:-$PWD}")" || return 1
  _loansim_install_github_skill "$project_dir" break-ui emilkowalski/skills \
    skills/break-ui 2f93ed7588b98677c9c7906ff60f9691dc4dd50a || return 1
  _loansim_install_github_skill "$project_dir" ui-ux-pro-max \
    nextlevelbuilder/ui-ux-pro-max-skill .claude/skills/ui-ux-pro-max \
    9488abeb7a5cb1c24b645e9bb1bc7a6c5cc59ac1 || return 1
  print -r -- "Use the UI skills as review guidance; PySide6 behavior needs its own tests."
}

loansim_skills_install_all_useful() {
  emulate -L zsh
  loansim_skills_install_core "${1:-$PWD}" || return 1
  loansim_skills_install_ui_optional "${1:-$PWD}"
}
