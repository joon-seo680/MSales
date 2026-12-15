import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler, TOKEN_KEY } from './api'
import IdleLock from './components/IdleLock'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!getToken())
  // 화면 잠금: null | 'idle'(사용 없음) | 'expired'(로그인 시간 지남·다른 창에서 잠금). 잠겨도 user·화면 내용은 그대로 둔다
  const [locked, setLocked] = useState(null)
  const userRef = useRef(null)
  userRef.current = user

  useEffect(() => {
    if (!getToken()) return
    api('/auth/me')
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false))
  }, [])

  // 로그인 중에 401(로그인 시간 지남)이 나면 로그인 화면으로 보내지 않고 잠금 → 다시 로그인하면 보던 화면 그대로
  useEffect(() => {
    setUnauthorizedHandler(user ? () => setLocked((l) => l || 'expired') : null)
    return () => setUnauthorizedHandler(null)
  }, [user])

  // 다른 탭에서 잠그거나 로그아웃 → 이 탭도 잠금. 다른 탭에서 다시 로그인 → 같은 사람이면 이 탭도 풀림
  useEffect(() => {
    const onStorage = (e) => {
      if (e.key !== TOKEN_KEY || !userRef.current) return
      if (!e.newValue) {
        setLocked((l) => l || 'other')
        return
      }
      api('/auth/me').then((me) => {
        if (me.id === userRef.current?.id) {
          setUser(me)
          setLocked(null)
        } else {
          window.location.href = '/'
        }
      }).catch(() => {})
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const login = async (username, password) => {
    const res = await api('/auth/login', { method: 'POST', body: { username, password } })
    setToken(res.access_token)
    setUser(res.user)
    setLocked(null)
  }

  const logout = () => {
    setToken(null)
    setUser(null)
    setLocked(null)
  }

  const lock = () => {
    setToken(null)
    setLocked('idle')
  }

  // 잠금 화면에서 같은 계정으로 다시 로그인
  const unlock = (password) => login(user.username, password)

  const can = (perm) => !!user?.permissions?.includes(perm)

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, can }}>
      {children}
      {user && <IdleLock user={user} locked={locked} onLock={lock} onUnlock={unlock} onLogout={logout} />}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
