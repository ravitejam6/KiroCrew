import { useQuery } from '@tanstack/react-query'
import { fetchDashboardConfig } from '../api/dashboardConfigQuery'
import { isMacPlatform } from './useKeyboardShortcuts'
import { useKeyboardLayout } from './useNavShortcutHint'
import { typesLetter } from './useTipShortcutCaps'

/**
 * The split-view shortcut: ⌘D on a Mac, Ctrl+D or ⌘D elsewhere, with no Shift
 * or Alt. On a Mac, Ctrl+D is a text field's delete-forward key, so it never
 * splits there. Both the single-chat listener and the grid read this one test.
 */
export function isSplitChord(e: KeyboardEvent): boolean {
  const primary = isMacPlatform() ? e.metaKey : e.metaKey || e.ctrlKey
  return primary && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd'
}

/**
 * Whether the chord does something here: Split View is on in Settings, read as the
 * chat page reads it, and a key of the user's layout types D. The shortcuts
 * reference leaves the row out otherwise. `error` is why the setting could not be read;
 * the caller shows it.
 */
export function useSplitChordWorks(): { works: boolean; error: Error | null } {
  const layout = useKeyboardLayout()
  const { data, error } = useQuery<{ session_grid?: boolean }>({ queryKey: ['dashboardConfig'], queryFn: fetchDashboardConfig, staleTime: 30_000 })
  return { works: data?.session_grid === true && typesLetter(layout, 'd'), error }
}
