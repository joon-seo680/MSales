import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Layout from '../components/Layout'
import { NotificationBell } from './Insight'

// M.SALES 메뉴. 영업 자료 화면은 sales.read, 수주 진행 현황은 회계·생산·구매도 본다(deal.read)
const R = 'sales.read'
// 묶음과 순서는 예전 앱(SNU, 3001)의 왼쪽 메뉴와 같다. 거기 없는 메뉴는 성격이 맞는 묶음 뒤에 둔다
const MENU = [
  {
    group: '개요',
    items: [
      { to: '/sales', label: '홈', icon: 'home', end: true, perm: R },
    ],
  },
  {
    group: '영업',
    items: [
      { to: '/sales/leads', label: '리드', icon: 'users', perm: R },
      { to: '/sales/accounts', label: '계정', icon: 'building', perm: R },
      { to: '/sales/opportunities', label: '기회', icon: 'target', perm: R },
      { to: '/sales/quotes', label: '견적', icon: 'doc', perm: R },
      { to: '/sales/orders', label: '수주', icon: 'clipboard', perm: R },
      { to: '/sales/deals', label: '수주 진행 현황', icon: 'columns', perm: 'deal.read' },
    ],
  },
  {
    group: '고객 관리',
    items: [
      { to: '/sales/projects', label: '프로젝트', icon: 'layers', perm: R },
      { to: '/sales/cases', label: 'VOC', icon: 'inbox', perm: R },
      { to: '/sales/contacts', label: '연락처', icon: 'contact', perm: R },
    ],
  },
  {
    group: '업무·협업',
    items: [
      { to: '/sales/activities', label: '업무', icon: 'list', perm: R },
      { to: '/sales/calendar', label: '캘린더', icon: 'calendar', perm: R },
      { to: '/sales/chatter', label: 'Chatter·그룹', icon: 'users', perm: R },
    ],
  },
  {
    group: '분석',
    items: [
      { to: '/sales/reports', label: '보고서', icon: 'chart', perm: R },
      { to: '/sales/forecast', label: '예측', icon: 'target', perm: R },
    ],
  },
  {
    group: '기준정보',
    items: [
      { to: '/sales/products', label: '제품', icon: 'cube', perm: R },
    ],
  },
  {
    group: '도구·관리',
    items: [
      { to: '/sales/import', label: '엑셀 가져오기', icon: 'layers', perm: 'sales.write' },
      { to: '/sales/owner-transfer', label: '담당자 일괄 변경', icon: 'users', perm: 'sales.manage' },
      { to: '/sales/payment-terms', label: '결제조건', icon: 'calc', perm: 'deal.write' },
      { to: '/sales/users', label: '사용자·권한', icon: 'key', perm: 'user.manage' },
      { to: '/sales/logs', label: '변경이력', icon: 'clock', perm: 'log.read' },
    ],
  },
]

const SALES = { key: 'sales', name: 'M.SALES', sub: '영업관리', menu: MENU, accountPath: '/sales/account', color: 'var(--info)', mark: 'S', cardTables: true, defaultOpen: ['영업'] }

// 머리줄 전역 검색: '/' 키로 바로 이동
function HeaderSearch() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const box = useRef(null)
  useEffect(() => {
    const on = (e) => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return
      e.preventDefault()
      box.current?.focus()
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [])
  if (!can('sales.read')) return <span />
  return (
    <form className="relative min-w-0 max-w-[420px] flex-1" role="search"
      onSubmit={(e) => { e.preventDefault(); if (q.trim().length > 1) { navigate(`/sales/search?q=${encodeURIComponent(q.trim())}`); box.current?.blur() } }}>
      <Icon name="search" className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input ref={box} className="input !pl-8" data-idle-lock placeholder="계정·견적·수주·연락처 찾기 ( / )" aria-label="전역 검색" value={q} onChange={(e) => setQ(e.target.value)} />
    </form>
  )
}

export default function SalesLayout() {
  return <Layout site={{ ...SALES, headerSearch: <HeaderSearch />, headerExtra: <NotificationBell /> }} />
}
