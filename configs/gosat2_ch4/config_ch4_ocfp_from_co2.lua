------------------------------------------------------------
--- GOSAT/GOSAT-2 CH4 full-physics retrieval seeded with
--- selected state-vector pieces from a previous CO2 retrieval.
------------------------------------------------------------

require "gosat_base_config"
require "ch4_ocfp_common"

config = GosatBaseConfig:new()
configure_gosat_ch4_ocfp(config)

local l2_retrieval_file = os.getenv("l2_retrieval_file")
if not l2_retrieval_file then
   error('The "l2_retrieval_file" environmental variable must be defined')
end

local l2_ret = HdfFile(l2_retrieval_file)
local ret_sv_names = l2_ret:read_string_vector("/RetrievedStateVector/state_vector_names", 0)
local ret_sv_values = l2_ret:read_double_2d("/RetrievedStateVector/state_vector_result")

function get_sv_values_by_name(search_name)
   local sv_indexes = {}
   for sv_idx = 0, ret_sv_names:size() - 1 do
      local curr_name = ret_sv_names:value(sv_idx)
      if curr_name == search_name or curr_name:find(search_name, 1, true) then
         table.insert(sv_indexes, sv_idx)
      end
   end

   local sv_sub = Blitz_double_array_1d(#sv_indexes)
   for sub_idx, sv_idx in ipairs(sv_indexes) do
      sv_sub:set(sub_idx - 1, ret_sv_values(0, sv_idx))
   end
   return sv_sub
end

function retrieved_ap(search_name, orig_ap_func, optional)
   return function(self)
      local ap_vals = nil
      if orig_ap_func then
         ap_vals = orig_ap_func(self)
      end

      local ret_vals = get_sv_values_by_name(search_name)
      if ret_vals:rows() > 0 then
         if ap_vals then
            local ncopy = math.min(ap_vals:rows(), ret_vals:rows())
            for i = 0, ncopy - 1 do
               ap_vals:set(i, ret_vals(i))
            end
         else
            ap_vals = ret_vals
         end
      elseif (not optional) and (not ap_vals) then
         error("Could not find required CO2 state-vector item: " .. search_name)
      end

      return ap_vals
   end
end

function retrieved_ap_i(search_name, orig_ap_func, optional)
   return function(self, i)
      local desc_band_name = self.config.common.desc_band_name:value(i)
      local orig_i = nil
      if orig_ap_func then
         orig_i = function(obj)
            return orig_ap_func(obj, i)
         end
      end
      return retrieved_ap(search_name .. " " .. desc_band_name, orig_i, optional)(self)
   end
end

local orig_lambertian_ap = config.fm.atmosphere.ground.lambertian.apriori
config.fm.atmosphere.ground.lambertian.apriori =
   retrieved_ap_i("Ground Lambertian", orig_lambertian_ap, true)

local orig_pressure_ap = config.fm.atmosphere.pressure.apriori
config.fm.atmosphere.pressure.apriori =
   retrieved_ap("Surface Pressure", orig_pressure_ap, true)

local orig_temperature_ap = config.fm.atmosphere.temperature.apriori
config.fm.atmosphere.temperature.apriori =
   retrieved_ap("Temperature Offset", orig_temperature_ap, true)

local orig_co2_ap = config.fm.atmosphere.absorber.CO2.apriori
config.fm.atmosphere.absorber.CO2.apriori =
   retrieved_ap("CO2 VMR", orig_co2_ap, true)

local h2o_vals = get_sv_values_by_name("H2O Scaling factor")
if h2o_vals:rows() > 0 then
   config.fm.atmosphere.absorber.H2O.scale_apriori = h2o_vals(0)
end

local orig_disp_ap = config.fm.instrument.dispersion.apriori
function retrieved_dispersion_ap(self, i)
   local disp_vals = orig_disp_ap(self, i)
   local desc_band_name = self.config.common.desc_band_name:value(i)
   local ret_vals = get_sv_values_by_name("Instrument Dispersion " .. desc_band_name)
   local ncopy = math.min(disp_vals.value:rows(), ret_vals:rows())
   for k = 0, ncopy - 1 do
      disp_vals.value:set(k, ret_vals(k))
   end
   if self.config.diagnostic then
      if ret_vals:rows() > 0 then
         print("Instrument Dispersion " .. desc_band_name .. " seeded from CO2")
      else
         print("Instrument Dispersion " .. desc_band_name .. " kept from L1B")
      end
   end
   return disp_vals
end
config.fm.instrument.dispersion.apriori = retrieved_dispersion_ap

config:do_config()
