import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import './index.css'
import { AuthProvider, useAuth } from './auth'
import Login from './pages/Login'
import Users from './pages/Users'
import Logs from './pages/Logs'
import Account from './pages/Account'
import SalesLayout from './sales/SalesLayout'
import { SalesHome } from './sales/SalesPages'
import { AccountList } from './sales/Accounts'
import { AccountDetail, AccountRelated } from './sales/AccountDetail'
import { ContactDetail, ContactList } from './sales/Contacts'
import { OppDetail, OppList } from './sales/Opportunities'
import { ProductDetail, ProductList } from './sales/Products'
import { QuoteDetail, QuoteForm, QuoteList } from './sales/Quotes'
import { OrderDetail, OrderForm, OrderList } from './sales/Orders'
import { LeadDetail, LeadList } from './sales/Leads'
import { ForecastPage } from './sales/Forecast'
import { ReportsPage } from './sales/Reports'
import { CaseDetail, CaseList } from './sales/Cases'
import { ImportPage } from './sales/Import'
import { OwnerTransferPage } from './sales/Team'
import { DealBoard, DealDetail } from './sales/Deals'
import { PaymentTerms } from './sales/PaymentTerms'
import { ActivityList } from './sales/ActivityList'
import { CalendarPage } from './sales/Calendar'
import { ProjectDetail, ProjectList } from './sales/Projects'
import { ChatterPage } from './sales/Chatter'
import { ReportEdit, ReportNew, ReportView } from './sales/ReportBuilder'
import { SearchPage } from './sales/Search'

function Protected({ children, perm }) {
  const { user, loading, can } = useAuth()
  if (loading) return <div className="p-8 text-slate-500">불러오는 중…</div>
  if (!user) return <Navigate to="/login" replace />
  if (perm && !can(perm)) return <div className="p-8">이 화면을 볼 권한이 없습니다.</div>
  return children
}

// 첫 화면: 영업·관리자는 홈, 회계·생산·구매는 수주 진행 현황
function Start() {
  const { user, loading, can } = useAuth()
  if (loading) return <div className="p-8 text-slate-500">불러오는 중…</div>
  if (!user) return <Navigate to="/login" replace />
  if (can('sales.read')) return <Navigate to="/sales" replace />
  if (can('deal.read')) return <Navigate to="/sales/deals" replace />
  return <div className="p-8">사용할 수 있는 화면이 없습니다. 관리자에게 역할 지정을 요청하세요.</div>
}

const HomeOrDeals = () => (useAuth().can('sales.read') ? <SalesHome /> : <Navigate to="/sales/deals" replace />)

// [주소, 화면, 권한]. 권한을 안 적으면 sales.read (영업 자료)
const PAGES = [
  ['accounts', <AccountList />], ['accounts/:id', <AccountDetail />], ['accounts/:id/:list', <AccountRelated />],
  ['contacts', <ContactList />], ['contacts/:id', <ContactDetail />],
  ['opportunities', <OppList />], ['opportunities/:id', <OppDetail />],
  ['leads', <LeadList />], ['leads/:id', <LeadDetail />],
  ['quotes', <QuoteList />], ['quotes/new', <QuoteForm />, 'sales.write'], ['quotes/:id', <QuoteDetail />], ['quotes/:id/edit', <QuoteForm />, 'sales.write'],
  ['orders', <OrderList />], ['orders/new', <OrderForm />, 'sales.write'], ['orders/:id', <OrderDetail />], ['orders/:id/edit', <OrderForm />, 'sales.write'],
  ['deals', <DealBoard />, 'deal.read'], ['deals/:id', <DealDetail />, 'deal.read'],
  ['cases', <CaseList />], ['cases/:id', <CaseDetail />],
  ['products', <ProductList />], ['products/:id', <ProductDetail />],
  ['activities', <ActivityList />], ['calendar', <CalendarPage />],
  ['projects', <ProjectList />], ['projects/:id', <ProjectDetail />],
  ['chatter', <ChatterPage />], ['search', <SearchPage />],
  ['forecast', <ForecastPage />], ['reports', <ReportsPage />],
  ['reports/new', <ReportNew />], ['reports/:id', <ReportView />], ['reports/:id/edit', <ReportEdit />, 'sales.write'],
  ['report-builder/*', <Navigate to="/sales/reports" replace />], // 예전 '보고서 작성기' 주소
  ['import', <ImportPage />], ['owner-transfer', <OwnerTransferPage />, 'sales.manage'],
  ['payment-terms', <PaymentTerms />, 'deal.read'],
  ['users', <Users />, 'user.manage'], ['logs', <Logs />, 'log.read'],
  ['account', <Account />, 'sales.access'],
]

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route index element={<Start />} />
          <Route path="sales" element={<Protected><SalesLayout /></Protected>}>
            <Route index element={<HomeOrDeals />} />
            {PAGES.map(([path, page, perm = 'sales.read']) => <Route key={path} path={path} element={<Protected perm={perm}>{page}</Protected>} />)}
            <Route path="*" element={<div className="p-8">없는 주소입니다. 왼쪽 메뉴에서 화면을 고르세요.</div>} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>,
)

// 휴대폰 '홈 화면에 추가'(앱처럼 열기)용 서비스 워커. HTTPS(또는 localhost)에서만 등록된다
if ('serviceWorker' in navigator && window.isSecureContext && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}
