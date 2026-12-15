"""Numerical and leakage tests for the supplementary Phase 2 protocol."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import numpy as np
from scipy import sparse
from supplementary.downstream_prediction import ridge_path,nearest,knn_predict,metrics
from supplementary.downstream_common import inverse,transform
from supplementary.downstream_cv import excluded_split

def test_ridge_path_matches_objective_and_unpenalized_intercept():
 rng=np.random.default_rng(77);x=rng.normal(size=(60,7));x[:,6]=4;q=rng.normal(size=(8,7));q[:,6]=4;u=3+x[:,0]*2+rng.normal(size=60)
 alphas=[1e-6,1,1e6];actual,zero=ridge_path(x,u,q,alphas);assert zero==1
 sd=x.std(0);sd[sd==0]=1;z=(x-x.mean(0))/sd;v=(q-x.mean(0))/sd
 for j,a in enumerate(alphas):
  b=np.linalg.solve(z.T@z+a*np.eye(7),z.T@(u-u.mean()));np.testing.assert_allclose(actual[:,j],v@b+u.mean(),atol=1e-8)

def test_exact_knn_ties_use_canonical_id_order():
 sim=np.ones((150,150));train=np.arange(10,150)[::-1];ix,score=nearest(sim,np.array([0,1]),train,101)
 np.testing.assert_array_equal(ix[0],np.arange(10,111));u=np.arange(150,dtype=float);p,w=knn_predict(ix,score,u,dict(k=5,weighting='exponential',tau=.025));np.testing.assert_allclose(p,[12,12]);np.testing.assert_allclose(w,.2)

def test_nearest_matches_full_lexicographic_sort():
 rng=np.random.default_rng(9);x=rng.normal(size=(300,9));sim=x@x.T;sim[0,4:200]=123;tr=np.arange(3,300);q=np.array([0,1,2]);i,s=nearest(sim,q,tr)
 for n,j in enumerate(q):expected=tr[np.lexsort((tr,-sim[j,tr]))[:101]];np.testing.assert_array_equal(i[n],expected)

def test_shared_large_parcel_excluded_without_geometry_contact():
 support=sparse.csr_matrix([[1,0],[1,0],[0,1]]);geo=sparse.csr_matrix((3,3));tr,b,s,_,shared=excluded_split([1,2],[0],geo,support,True);np.testing.assert_array_equal(tr,[2]);np.testing.assert_array_equal(s,[1]);assert shared==0

def test_transformed_average_not_original_mean_and_negative_r2():
 y=np.array([0.,99.]);u=transform(y,'total_population');assert np.isclose(inverse(np.array([u.mean()]),'total_population')[0],9)
 assert metrics(np.array([0.,1.,2.]),np.array([20.,20.,20.]))['r2']<0
