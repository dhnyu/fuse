# Isolated Stage1 graph: currentness of historical scientific stores unaffected.
list_geoext_v1 <- list(
  tar_target(geoext_sources,geoext_source_paths(),format="file",resources=geoext_cpu),
  tar_target(geoext_contract,{geoext_sources;geoext_contract_files()},format="file",resources=geoext_cpu),
  tar_target(geoext_pilot,{geoext_contract;geoext_sources;geoext_stage("pilot")},format="file",resources=geoext_cpu),
  tar_target(geoext_production,{geoext_pilot;geoext_contract;geoext_sources;geoext_stage("produce")},format="file",resources=geoext_cpu),
  tar_target(geoext_acceptance,{geoext_production;geoext_pilot;geoext_contract;geoext_sources;geoext_stage("accept")},format="file",resources=geoext_cpu)
)
