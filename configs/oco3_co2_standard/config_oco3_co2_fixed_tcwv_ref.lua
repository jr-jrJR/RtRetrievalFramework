require "oco3_base_config"
require "single_band_support"

config = Oco3BaseConfig:new()

config.which_spectrometers = "WCO2 SCO2"
config.absco_path = os.getenv("ABSCO_PATH") or "/home/user/ABSCO"
config.fm.atmosphere.absorber.gases = {"CO2", "H2O"}

config.fm.atmosphere.absorber.CO2.apriori =
   ConfigCommon.reference_co2_apriori_met_apriori
config.fm.atmosphere.absorber.CO2.absco =
   "ABSCO_4700_6500_CO2_merged.h5"
config.fm.atmosphere.absorber.CO2.creator =
   ConfigCommon.vmr_level_scaled
config.fm.atmosphere.absorber.CO2.vmr_profile =
   config.fm.atmosphere.absorber.CO2.apriori
config.fm.atmosphere.absorber.CO2.scale_apriori = 1.0
config.fm.atmosphere.absorber.CO2.scale_cov = 0.0025

config.fm.atmosphere.absorber.H2O.absco =
   "ABSCO_4700_6500_AND_12800_13300_H2O_merged.h5"
config.fm.atmosphere.absorber.H2O.scale_apriori =
   tonumber(os.getenv("FIXED_TCWV_SCALE") or "1.0")
config.fm.atmosphere.absorber.H2O.retrieved = false

local base_aod = tonumber(os.getenv("FIXED_AOD_BASE") or "0.0388244")
local fixed_aod = math.max(base_aod, 1.0e-6)

local function fixed_aod_apriori()
   local ap = Blitz_double_array_1d(3)
   ap:set(0, math.log(fixed_aod))
   ap:set(1, 0.03)
   ap:set(2, 0.04)
   return ap
end

local function fixed_aod_covariance()
   local cov = Blitz_double_array_2d(3, 3)
   cov:set(Range.all(), Range.all(), 0.0)
   cov:set(0, 0, 1e-20)
   cov:set(1, 1, 1e-20)
   cov:set(2, 2, 1e-20)
   return cov
end

config.fm.atmosphere.aerosol.creator = ConfigCommon.aerosol_creator
config.fm.atmosphere.aerosol.aerosols = {"ST_FIXED"}
config.fm.atmosphere.aerosol.ST_FIXED = {
   creator = ConfigCommon.aerosol_log_shape_gaussian,
   apriori = fixed_aod_apriori,
   covariance = fixed_aod_covariance,
   property = ConfigCommon.hdf_aerosol_property("strat"),
   retrieved = false,
}

config.fm.rt.creator = ConfigCommon.radiative_transfer_lrad
config.fm.rt.nstream = 8
config.solver.max_iteration = 5

init_single_band_support(config)
config:do_config()
