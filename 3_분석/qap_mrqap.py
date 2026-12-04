# -*- coding: utf-8 -*-
"""QAP 상관과 MRQAP(DSP, Dekker et al., 2007) 함수. NumPy로 구현.
38_MRQAP_전수.py가 이 파일에서 함수 정의만 골라 불러 쓴다(np와 N_PERM은 불러 쓰는 쪽에서 넣어 준다)."""


def offdiag(M):
    n = M.shape[0]
    m = ~np.eye(n, dtype=bool)
    return M[m]


def pearson(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else 0.0


def qap_corr(A, B, rng, n_perm=N_PERM):
    """행·열 동시 순열로 귀무분포 구성"""
    r_obs = pearson(offdiag(A), offdiag(B))
    b = offdiag(B)
    cnt = 0
    dist = np.empty(n_perm)
    n = A.shape[0]
    for i in range(n_perm):
        p = rng.permutation(n)
        r = pearson(offdiag(A[np.ix_(p, p)]), b)
        dist[i] = r
        if abs(r) >= abs(r_obs):
            cnt += 1
    return r_obs, (cnt + 1) / (n_perm + 1), dist


def mrqap(Y, Xs, names, rng, n_perm=N_PERM):
    """
    Dekker Semi-Partialling MRQAP

    순열 10,000회를 감당하도록 다음과 같이 계산한다.

      ① 순열과 무관한 잔차화(others, resid)는 순열 밖에서 한 번만 한다.
      ② 순열마다 전체 회귀(lstsq)를 다시 풀지 않고 Frisch-Waugh-Lovell로 계수만 뽑는다.
         다변량 회귀에서 j번째 계수는 "다른 설명변수를 제거한 j열"과 y의 단순 회귀 계수와 같으므로,
         others의 QR를 한 번 구해 두면 순열마다 사영 한 번(O(N·k))으로 끝난다.

    FWL 축약이 원래 lstsq와 같은 값을 주는지 관측치에서 검산하며, 어긋나면 즉시 중단한다.
    """
    y = offdiag(Y)
    X = np.column_stack([offdiag(x) for x in Xs])
    N, k = X.shape
    X1 = np.column_stack([np.ones(N), X])
    beta = np.linalg.lstsq(X1, y, rcond=None)[0]
    yhat = X1 @ beta
    r2 = 1 - ((y - yhat) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    n = Y.shape[0]
    off = ~np.eye(n, dtype=bool)

    # ── 순열과 무관한 부분을 미리 계산 ──
    pre = []
    for j in range(k):
        others = np.column_stack([np.ones(N)] +
                                 [X[:, m] for m in range(k) if m != j])
        Q, _ = np.linalg.qr(others)                 # 사영용 정규직교기저
        resid = X[:, j] - Q @ (Q.T @ X[:, j])       # 다른 설명변수 제거분
        Rm = np.zeros((n, n))
        Rm[off] = resid
        # 검산 — FWL로 뽑은 계수가 lstsq 계수와 같아야 함
        b_fwl = float(resid @ y / (resid @ resid))
        if not np.isclose(b_fwl, beta[j + 1], rtol=1e-6, atol=1e-9):
            raise SystemExit(f"★ FWL 검산 실패 ({names[j]}): "
                             f"{b_fwl:.6f} vs {beta[j+1]:.6f}")
        pre.append((Q, Rm))

    # ── DSP와 FLSP를 산출 ──
    # Dekker, Krackhardt & Snijders(2007)의 정의를 따른다.
    #
    #   식 (17) DSP        Y = β·π(ε̂_XZ) + γZ + E
    #                      → X_j를 나머지에 회귀한 잔차를 순열한 뒤,
    #                        원래 y를 [순열잔차, 나머지]에 회귀
    #
    #   식 (12)(13) FLSP   Y^π = γ̂Z + π(ε̂_YZ)
    #                      → y를 나머지에 회귀한 잔차를 순열해 종속변수를
    #                        재구성하고 전체 모형을 다시 적합
    #
    # 잔차화한 y를 순열잔차에 직접 회귀하는 partialing 방식(같은 논문 3.2.3)은 쓰지 않는다.
    pre2 = []
    for j in range(k):
        Q = pre[j][0]
        e_y = y - Q @ (Q.T @ y)          # y를 '나머지'에 회귀한 잔차
        Ry = np.zeros((n, n)); Ry[off] = e_y
        e_x = X[:, j] - Q @ (Q.T @ X[:, j])
        pre2.append(dict(yhat=y - e_y, Ry=Ry, e_x=e_x, dxx=float(e_x @ e_x)))

    cnt_dsp = np.zeros(k)
    cnt_coef = np.zeros(k)  # 비교용: 회귀계수 크기로 비교한 횟수
    t_obs = [abs(float(P2["e_x"] @ y)) / np.sqrt(P2["dxx"]) if P2["dxx"] > 0 else np.nan for P2 in pre2]
    cnt_fl = np.zeros(k)
    for _ in range(n_perm):
        p = rng.permutation(n)
        for j in range(k):
            Q, Rm = pre[j]
            P2 = pre2[j]
            # DSP — 순열된 X 잔차를 설명변수로 넣고 원래 y를 회귀 (식 17)
            rp = Rm[np.ix_(p, p)][off]
            r = rp - Q @ (Q.T @ rp)
            d = r @ r
            # 비교 통계량은 t 통계량(Dekker et al., 2007의 pivotal 통계량). 다른 설명변수를 제거한 뒤의 잔차 제곱합이 순열과 무관하므로
            # |t|의 크기 비교는 |r'y| / sqrt(r'r)의 크기 비교와 같다.
            if d > 0 and abs(float(r @ y)) / np.sqrt(d) >= t_obs[j] * (1 - 1e-12):
                cnt_dsp[j] += 1
            if d > 0 and abs(float(r @ y / d)) >= abs(beta[j + 1]):
                cnt_coef[j] += 1
            # FLSP — y 잔차를 순열해 종속변수를 재구성하고 재적합 (식 12·13)
            ystar = P2['yhat'] + P2['Ry'][np.ix_(p, p)][off]
            e_star = ystar - Q @ (Q.T @ ystar)
            if P2['dxx'] > 0 and \
               abs(float(P2['e_x'] @ e_star / P2['dxx'])) >= abs(beta[j + 1]):
                cnt_fl[j] += 1
    p_dsp = (cnt_dsp + 1) / (n_perm + 1)
    mrqap.last_p_coef = (cnt_coef + 1) / (n_perm + 1)
    p_fl = (cnt_fl + 1) / (n_perm + 1)
    return beta, r2, p_dsp, p_fl


def std_beta(Y, Xs, beta, r2=None):
    """표준화 계수 β = B · sd(x) / sd(y).

    r2를 주면 R² = Σ β_j · r(y, x_j)로 검산하고 어긋나면 중단한다.
    """
    y = offdiag(Y)
    X = np.column_stack([offdiag(x) for x in Xs])
    bs = np.asarray(beta[1:]) * X.std(axis=0) / y.std()
    if r2 is not None:
        chk = sum(bs[j] * pearson(y, X[:, j]) for j in range(X.shape[1]))
        if not np.isclose(chk, r2, rtol=1e-8, atol=1e-10):
            raise SystemExit(f"★ 표준화 계수 검산 실패: Σβr {chk:.6f} vs R² {r2:.6f}")
    return bs
