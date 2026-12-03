#!/usr/bin/env bash
# Bash completion for manage_customizations.py
# Source this file in your .bashrc:
#   source /path/to/scripts/manage_customizations_completion.bash
# Or copy to /etc/bash_completion.d/ or ~/.bash_completion

_manage_customizations() {
    local cur prev words cword
    _init_completion || return

    local cmd=""
    local i
    for ((i=1; i < cword; i++)); do
        case "${words[i]}" in
            list|list-installed|install-skill|uninstall-skill|install-agent|uninstall-agent|install-plugin|uninstall-plugin|install-all|uninstall-all|interactive|install-skills|install-agents|install-instructions|update|verify)
                cmd="${words[i]}"
                break
                ;;
        esac
    done

    # Complete the command itself
    if [[ -z "$cmd" ]]; then
        COMPREPLY=($(compgen -W "list list-installed install-skill uninstall-skill install-agent uninstall-agent install-plugin uninstall-plugin install-all uninstall-all interactive install-skills install-agents install-instructions update verify" -- "$cur"))
        return
    fi

    # Complete options for commands that accept them
    case "$cmd" in
        install-skill|install-agent|install-plugin)
            case "$prev" in
                --target)
                    COMPREPLY=($(compgen -W "global workspace" -- "$cur"))
                    return
                    ;;
                --workspace-path)
                    _filedir
                    return
                    ;;
            esac
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--target --workspace-path --overwrite --dry-run" -- "$cur"))
                return
            fi
            ;;
        uninstall-skill|uninstall-agent|uninstall-plugin)
            case "$prev" in
                --target)
                    COMPREPLY=($(compgen -W "global workspace" -- "$cur"))
                    return
                    ;;
                --workspace-path)
                    _filedir
                    return
                    ;;
            esac
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--target --workspace-path" -- "$cur"))
                return
            fi
            ;;
        update)
            case "$prev" in
                --target)
                    COMPREPLY=($(compgen -W "global workspace" -- "$cur"))
                    return
                    ;;
                --workspace-path)
                    _filedir
                    return
                    ;;
            esac
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--target --workspace-path --backup --dry-run" -- "$cur"))
                return
            fi
            ;;
        install-skills|install-agents|install-instructions)
            case "$prev" in
                --target)
                    COMPREPLY=($(compgen -W "global workspace" -- "$cur"))
                    return
                    ;;
                --workspace-path)
                    _filedir
                    return
                    ;;
            esac
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--target --workspace-path --dry-run" -- "$cur"))
                return
            fi
            ;;
        install-all)
            case "$prev" in
                --target)
                    COMPREPLY=($(compgen -W "global workspace" -- "$cur"))
                    return
                    ;;
                --workspace-path)
                    _filedir
                    return
                    ;;
            esac
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--target --workspace-path --dry-run" -- "$cur"))
                return
            fi
            ;;
    esac

    # Complete positional arguments
    local repo_root
    repo_root="$(dirname "$(dirname "$(realpath "${words[0]}")")")"
    case "$cmd" in
        install-skill|uninstall-skill)
            local skills=()
            if [[ -d "$repo_root/plugins" ]]; then
                for d in "$repo_root"/plugins/*/skills/*/; do
                    [[ -f "$d/SKILL.md" ]] && skills+=("$(basename "$d")")
                done
            fi
            COMPREPLY=($(compgen -W "${skills[*]}" -- "$cur"))
            ;;
        install-agent|uninstall-agent)
            local agents=()
            if [[ -d "$repo_root/plugins" ]]; then
                for f in "$repo_root"/plugins/*/agents/*.agent.md; do
                    [[ -f "$f" ]] && agents+=("$(basename "$f" .agent.md)")
                done
            fi
            COMPREPLY=($(compgen -W "${agents[*]}" -- "$cur"))
            ;;
        install-plugin|uninstall-plugin)
            local plugins=()
            if [[ -d "$repo_root/plugins" ]]; then
                for d in "$repo_root"/plugins/*/; do
                    [[ -f "$d/plugin.json" ]] && plugins+=("$(basename "$d")")
                done
            fi
            COMPREPLY=($(compgen -W "${plugins[*]}" -- "$cur"))
            ;;
    esac
}

complete -F _manage_customizations manage_customizations.py
complete -F _manage_customizations ./scripts/manage_customizations.py
complete -F _manage_customizations python3
