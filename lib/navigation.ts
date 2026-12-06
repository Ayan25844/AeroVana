import { NAV_ITEMS } from '@/lib/config'

export interface Crumb {
  label: string
  href?: string
}

export interface RouteInfo {
  title: string
  crumbs: Crumb[]
}

export function describeRoute(pathname: string): RouteInfo {
  const [root, id, sub] = pathname.split('/').filter(Boolean)
  const decodedId = id ? decodeURIComponent(id) : null

  if (!root) {
    return { title: 'Overview', crumbs: [{ label: 'Overview' }] }
  }

  if (root === 'tasks' && decodedId && sub === 'analytics') {
    return {
      title: 'Task analytics',
      crumbs: [
        { label: 'Task Library', href: '/tasks' },
        { label: decodedId, href: `/tasks/${id}` },
        { label: 'Analytics' },
      ],
    }
  }

  if (root === 'tasks' && decodedId) {
    return {
      title: 'Visual task',
      crumbs: [{ label: 'Task Library', href: '/tasks' }, { label: decodedId }],
    }
  }

  if (root === 'evaluations' && decodedId) {
    return {
      title: 'Evaluation results',
      crumbs: [{ label: 'Evaluate Models', href: '/evaluate' }, { label: decodedId }],
    }
  }

  const item = NAV_ITEMS.find((navItem) => navItem.href === `/${root}`)
  const label = item?.label ?? 'Page not found'
  return { title: label, crumbs: [{ label }] }
}
