source("R/geoext_descriptors.R")
channels <- c("SN_B_B", "SN_B_R", "SN_B_Pout", "SN_R_R", "SN_R_Pout", "SN_Pout_Pout", "INT_B_B", "INT_B_R", "CON_R_R", "INT_R_R")
nodes <- function(types) data.frame(local_entity_id = seq_along(types) - 1L, entity_type = types)
edges <- function(pairs, masks = rep(1L, nrow(pairs))) {
  data.frame(source_local_entity_id = c(pairs[,1], pairs[,2]), destination_local_entity_id = c(pairs[,2], pairs[,1]),
             relation_mask = c(masks, vapply(masks, function(m) if (m == 2L) 4L else m, integer(1))))
}
none <- data.frame(source_local_entity_id = integer(), destination_local_entity_id = integer(), relation_mask = integer())
getv <- function(g, key) unname(g$descriptors[[paste0("geoext_v1.", key)]]$value)

testthat::test_that("reciprocal/multiplex masks count one pair and preserve layers", {
  g <- geoext_graph(nodes(c("B","R")), edges(matrix(c(0,1), ncol=2), 9L), channels)
  testthat::expect_equal(g$qc$E, 1); testthat::expect_equal(g$qc$union_degree_sum, 2)
  testthat::expect_equal(getv(g,"relation_endpoint_intensity.SN_B_R"), 1)
  testthat::expect_equal(getv(g,"relation_endpoint_intensity.INT_B_R"), 1)
  testthat::expect_equal(getv(g,"relation_endpoint_intensity.CON_R_R"), 0)
  testthat::expect_equal(getv(g,"union_degree_sd"), 0)
})
testthat::test_that("inverse/unique-host/eligibility failures are rejected", {
  n <- nodes(c("B","B","P")); e <- edges(matrix(c(0,2),ncol=2),2L)
  g <- geoext_graph(n,e,channels);testthat::expect_equal(g$qc$cnt_count,1)
  bad <- e;bad$relation_mask[2] <- 2L
  testthat::expect_error(geoext_graph(n,bad,channels),"Inverse")
  testthat::expect_error(geoext_graph(n,edges(matrix(c(0,2,1,2),ncol=2,byrow=TRUE),c(2L,2L)),channels),"Multiple hosts")
  testthat::expect_error(geoext_graph(n,rbind(e,edges(matrix(c(1,2),ncol=2))),channels),"Contained POI")
  testthat::expect_error(geoext_graph(n,edges(matrix(c(0,2),ncol=2),8L),channels),"Inapplicable")
  testthat::expect_error(geoext_graph(n,e[1,,drop=FALSE],channels),"reciprocal")
})
testthat::test_that("empty, singleton and edgeless values use explicit nulls", {
  a <- geoext_graph(nodes(character()),none,channels)
  testthat::expect_null(getv(a,"union_lcc_fraction"))
  b <- geoext_graph(nodes("B"),none,channels)
  testthat::expect_null(getv(b,"union_degree_sd"));testthat::expect_equal(getv(b,"union_lcc_fraction"),1)
  testthat::expect_equal(getv(b,"relation_endpoint_intensity.SN_B_B"),0)
  testthat::expect_null(getv(b,"relation_endpoint_intensity.SN_B_R"))
  c <- geoext_graph(nodes(rep("B",3)),none,channels)
  testthat::expect_equal(getv(c,"union_degree_sd"),0);testthat::expect_equal(getv(c,"union_isolated_fraction"),1)
  testthat::expect_equal(getv(c,"union_lcc_fraction"),1/3)
})
testthat::test_that("equal pooled means conceal degree variability", {
  n <- nodes(rep("B",4))
  star <- geoext_graph(n,edges(matrix(c(0,1,0,2,0,3),ncol=2,byrow=TRUE)),channels)
  path <- geoext_graph(n,edges(matrix(c(0,1,1,2,2,3),ncol=2,byrow=TRUE)),channels)
  testthat::expect_equal(star$qc$E,path$qc$E)
  testthat::expect_equal(getv(star,"union_degree_sd"),sqrt(.75))
  testthat::expect_equal(getv(path,"union_degree_sd"),.5)
})
testthat::test_that("equal degree sequences can have different components", {
  n <- nodes(rep("B",6))
  ring <- matrix(c(0,1,1,2,2,3,3,4,4,5,5,0),ncol=2,byrow=TRUE)
  tri <- matrix(c(0,1,1,2,2,0,3,4,4,5,5,3),ncol=2,byrow=TRUE)
  a <- geoext_graph(n,edges(ring),channels);b <- geoext_graph(n,edges(tri),channels)
  testthat::expect_equal(getv(a,"union_degree_sd"),0);testthat::expect_equal(getv(b,"union_degree_sd"),0)
  testthat::expect_equal(getv(a,"union_lcc_fraction"),1);testthat::expect_equal(getv(b,"union_lcc_fraction"),.5)
})
testthat::test_that("typed mixtures differ with identical union event counts", {
  n <- nodes(c("B","B","R","R"))
  a <- geoext_graph(n,edges(matrix(c(0,1),ncol=2)),channels)
  b <- geoext_graph(n,edges(matrix(c(0,2),ncol=2)),channels)
  testthat::expect_equal(a$qc$E,b$qc$E)
  testthat::expect_equal(getv(a,"relation_endpoint_intensity.SN_B_B"),1)
  testthat::expect_equal(getv(b,"relation_endpoint_intensity.SN_B_B"),0)
  testthat::expect_equal(getv(b,"relation_endpoint_intensity.SN_B_R"),.5)
})
testthat::test_that("road geometric intersection is not network connectivity", {
  n <- nodes(rep("R",2));g <- geoext_graph(n,edges(matrix(c(0,1),ncol=2),9L),channels)
  testthat::expect_equal(getv(g,"relation_endpoint_intensity.INT_R_R"),1)
  testthat::expect_equal(getv(g,"relation_endpoint_intensity.CON_R_R"),0)
  testthat::expect_equal(getv(g,"road_con_lcc_fraction"),.5)
  testthat::expect_equal(getv(g,"union_lcc_fraction"),1)
  # A clipped fragment without a retained source junction is represented by no
  # CON bit: never fabricate it from endpoint coincidence or union/SN edges.
  connected <- geoext_graph(n,edges(matrix(c(0,1),ncol=2),25L),channels)
  testthat::expect_equal(getv(connected,"road_con_lcc_fraction"),1)
})
testthat::test_that("containment prevalence and concentration are different", {
  testthat::expect_null(getv(geoext_graph(nodes("B"),none,channels),"poi_contained_fraction"))
  testthat::expect_equal(getv(geoext_graph(nodes(c("B","P")),none,channels),"poi_contained_fraction"),0)
  n <- nodes(c("B","B","P","P"))
  one <- geoext_graph(n,edges(matrix(c(0,2),ncol=2),2L),channels)
  testthat::expect_null(getv(one,"contained_poi_same_host_probability"))
  same <- geoext_graph(n,edges(matrix(c(0,2,0,3),ncol=2,byrow=TRUE),c(2L,2L)),channels)
  diff <- geoext_graph(n,edges(matrix(c(0,2,1,3),ncol=2,byrow=TRUE),c(2L,2L)),channels)
  testthat::expect_equal(getv(same,"poi_contained_fraction"),getv(diff,"poi_contained_fraction"))
  testthat::expect_equal(getv(same,"contained_poi_same_host_probability"),1)
  testthat::expect_equal(getv(diff,"contained_poi_same_host_probability"),0)
})
empty_poi <- function() {
  x <- data.frame(local_entity_id=integer())
  for(k in 1:6) {x[[paste0("CLASS_L",k,"_CODE")]] <- character();x[[paste0("CLASS_L",k,"_STATE")]] <- character()}
  x
}
testthat::test_that("GFA unavailable and clipped scaling are explicit", {
  b <- data.frame(A14=c(100,0,NA),A14_is_unavailable=c(FALSE,TRUE,TRUE),source_area_m2=rep(20,3),observed_area_m2=c(10,20,20),observed_gross_floor_area_m2=c(50,NA,NA))
  a <- geoext_attributes(b,empty_poi(),rep(list(character()),6))
  testthat::expect_equal(a$descriptors[['geoext_v1.building_gfa_log_mean']]$value,log(51))
  testthat::expect_equal(a$qc$gfa_known,1)
  b$observed_gross_floor_area_m2[1] <- 100
  testthat::expect_error(geoext_attributes(b,empty_poi(),rep(list(character()),6)),"GFA")
})
testthat::test_that("official ordering and invalid POI paths preserve sparse support", {
  p <- data.frame(local_entity_id=0:2)
  for(k in 1:6) {p[[paste0("CLASS_L",k,"_CODE")]] <- c(paste0("X",k),paste0("X",k),"UNKNOWN");p[[paste0("CLASS_L",k,"_STATE")]] <- "VALUE"}
  p$CLASS_L3_CODE[2] <- "Y3"
  b <- data.frame(A14=numeric(),A14_is_unavailable=logical(),source_area_m2=numeric(),observed_area_m2=numeric(),observed_gross_floor_area_m2=numeric())
  vocab <- rep(list(character()),6);vocab[[3]] <- c("X1/X2/Y3","X1/X2/X3")
  a <- geoext_attributes(b,p,vocab)
  testthat::expect_equal(a$descriptors[['geoext_v1.poi_l3_composition']]$value,c(.5,.5))
  testthat::expect_equal(a$qc$poi_path_support[[3]]$unknown,1)
  p$CLASS_L2_STATE[2] <- "MISSING";a <- geoext_attributes(b,p,vocab)
  testthat::expect_equal(a$descriptors[['geoext_v1.poi_l3_composition']]$value,c(0,1))
})
testthat::test_that("entity environment uses equal-object normalized means", {
  n <- nodes(c("B","B"));x <- data.frame(local_entity_id=0:1,entity_type="B",lc_valid_support_ratio=c(1,.5),dem_valid_support_ratio=1,dem_mean_m=c(10,20))
  for(i in 1:22)x[[sprintf("lc_fraction_%02d",i)]] <- 0
  x$lc_fraction_01 <- c(1,0);x$lc_fraction_02 <- c(0,1)
  e <- geoext_context(x,n,12)
  testthat::expect_equal(e$descriptors[['geoext_v1.entity_landcover_composition.B']]$value[1:2],c(.5,.5))
  testthat::expect_equal(e$descriptors[['geoext_v1.entity_elevation_contrast.B']]$value,3)
  x$lc_valid_support_ratio[1] <- 1 + .Machine$double.eps
  testthat::expect_silent(geoext_context(x,n,12))
  x$lc_fraction_01[1] <- .5;testthat::expect_error(geoext_context(x,n,12),"fraction")
})
