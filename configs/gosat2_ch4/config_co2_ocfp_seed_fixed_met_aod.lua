------------------------------------------------------------
--- GOSAT/GOSAT-2 CO2 seed retrieval for the two-stage CH4
--- OCFP workflow, with fixed met AOD aerosol scattering.
------------------------------------------------------------

require "gosat_base_config"

config = GosatBaseConfig:new()
config.diagnostic = os.getenv("GOSAT_DIAGNOSTIC") == "1"

GosatCo2SeedAlwaysLambertian = DispatchCreator:new()
function GosatCo2SeedAlwaysLambertian:get_creator()
   return ConfigCommon.ground_lambertian
end

GosatCo2SeedDispersionPolynomial = ConfigCommon.dispersion_polynomial:new()
function GosatCo2SeedDispersionPolynomial:units(i)
   return "cm^-1"
end
function GosatCo2SeedDispersionPolynomial:create()
   self.config.number_pixel = self:number_pixel()
   local res = {}
   for i = 1, self.config.number_pixel:rows() do
      local disp_coeff = self:coefficients(i)
      local disp_flag = self:retrieval_flag(i)
      local desc_band_name = self.config.common.desc_band_name:value(i - 1)
      if self.config.diagnostic then
         print("CO2 seed dispersion", i, disp_coeff, disp_coeff:rows(), desc_band_name,
               tonumber(self.config.number_pixel(i - 1)), self.is_one_based == true)
      end
      res[i] = DispersionPolynomial(
         disp_coeff,
         disp_flag,
         "cm^-1",
         desc_band_name,
         tonumber(self.config.number_pixel(i - 1)),
         self.is_one_based == true
      )
   end
   return res
end

config.static_file = os.getenv("GOSAT_STATIC_FILE") or
   os.getenv("static_file") or
   gosat_base_config_dir .. "/../input/l2_gosat_static_input.h5"
config.absco_path = os.getenv("ABSCO_PATH") or "/home/user/ABSCO"
config.absco_local_path = config.absco_path

config.fm.rt.creator = ConfigCommon.radiative_transfer_lrad
config.fm.rt.nstream = 8
config.solver.max_iteration = tonumber(os.getenv("GOSAT_CO2_MAX_ITER") or "7")

config.fm.instrument.dispersion.creator = GosatCo2SeedDispersionPolynomial
config.fm.instrument.dispersion.apriori = ConfigCommon.l1b_spectral_coefficient_i
config.fm.instrument.instrument_correction.ic_h_gain = {}
config.fm.instrument.instrument_correction.ic_m_gain = {}

config.fm.spectrum_effect.speceff_h_gain = {"solar_model"}
config.fm.spectrum_effect.speceff_m_gain = {"solar_model"}
config.fm.spectrum_effect.fluorescence.retrieved = false

config.fm.atmosphere.ground.creator = GosatCo2SeedAlwaysLambertian
config.fm.atmosphere.ground.lambertian.retrieve_bands = {true, true, true}

local base_aod = tonumber(os.getenv("FIXED_AOD_BASE") or "0.01")
local fixed_aod = math.max(base_aod, 1.0e-6)

local function fixed_met_aod_apriori()
   local ap = Blitz_double_array_1d(3)
   ap:set(0, math.log(fixed_aod))
   ap:set(1, 0.03)
   ap:set(2, 0.04)
   return ap
end

local function fixed_met_aod_covariance()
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
   apriori = fixed_met_aod_apriori,
   covariance = fixed_met_aod_covariance,
   property = ConfigCommon.hdf_aerosol_property("strat"),
   retrieved = false,
}

config.fm.atmosphere.absorber.gases = {"CO2", "H2O", "O2"}
config.fm.atmosphere.absorber.CO2.absco = "ABSCO_4700_6500_CO2_merged.h5"
config.fm.atmosphere.absorber.H2O.absco =
   "ABSCO_4700_6500_AND_12800_13300_H2O_merged.h5"
config.fm.atmosphere.absorber.O2.absco = "ABSCO_12900_13200_O2_merged.h5"

config:do_config()
