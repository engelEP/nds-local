import { NavLink } from 'react-router'

export interface Tab {
  to: string
  label: string
}

/** The sections of one page, as links: each has its address. The page does not move on changing. */
export function TabNav({ label, tabs }: { label: string; tabs: Tab[] }) {
  return (
    <nav aria-label={label} className="mb-5 border-b-2 border-frame">
      {/* They wrap rather than scroll: every section stays in sight. */}
      <ul className="flex flex-wrap gap-x-1">
        {tabs.map((tab) => (
          <li key={tab.to} className="grid">
            <NavLink
              to={tab.to}
              end
              preventScrollReset
              className={({ isActive }) =>
                `-mb-0.5 flex min-h-11 items-center justify-center rounded-t-md border-b-4 px-4 text-sm font-semibold ${
                  isActive
                    ? 'border-primary text-primary-text'
                    : 'border-transparent text-muted-foreground hover:bg-muted'
                }`
              }
            >
              {tab.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
