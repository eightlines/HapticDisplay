#include "board.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

enum { PIN_SDA = 0, PIN_SCL = 1, PIN_PWM_A = 4, PIN_PWM_B = 5, PIN_PWM_C = 6, PIN_DRV_EN = 7,
       PIN_LED = 8 /* active low */, PIN_NFAULT = 10 };
#define VM_CHANNEL ADC_CHANNEL_3     // GPIO 3, 100k / 10k divider
#define PWM_HZ     25000
#define PWM_BITS   LEDC_TIMER_11_BIT
#define PWM_MAX    2048

static i2c_master_dev_handle_t s_enc;
static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t s_cali;

void board_init(void)
{
    // Driver off before anything else
    gpio_config_t out = {.pin_bit_mask = BIT64(PIN_DRV_EN) | BIT64(PIN_LED), .mode = GPIO_MODE_OUTPUT};
    gpio_set_level(PIN_DRV_EN, 0);
    gpio_set_level(PIN_LED, 1);
    ESP_ERROR_CHECK(gpio_config(&out));
    gpio_config_t in = {.pin_bit_mask = BIT64(PIN_NFAULT), .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    ESP_ERROR_CHECK(gpio_config(&in));

    ledc_timer_config_t timer = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = PWM_BITS,
                                 .timer_num = LEDC_TIMER_0, .freq_hz = PWM_HZ, .clk_cfg = LEDC_USE_APB_CLK};
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    const int pins[3] = {PIN_PWM_A, PIN_PWM_B, PIN_PWM_C};
    for (int i = 0; i < 3; i++) {
        ledc_channel_config_t ch = {.gpio_num = pins[i], .speed_mode = LEDC_LOW_SPEED_MODE, .channel = i,
                                    .timer_sel = LEDC_TIMER_0, .duty = 0, .hpoint = 0};
        ESP_ERROR_CHECK(ledc_channel_config(&ch));
    }

    i2c_master_bus_config_t bus_cfg = {.i2c_port = I2C_NUM_0, .sda_io_num = PIN_SDA, .scl_io_num = PIN_SCL,
                                       .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7};
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));
    i2c_device_config_t dev = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x36, .scl_speed_hz = 400000};
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &dev, &s_enc));

    adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &s_adc));
    adc_oneshot_chan_cfg_t chan = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc, VM_CHANNEL, &chan));
    adc_cali_curve_fitting_config_t cal = {.unit_id = ADC_UNIT_1, .chan = VM_CHANNEL, .atten = ADC_ATTEN_DB_12,
                                           .bitwidth = ADC_BITWIDTH_DEFAULT};
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&cal, &s_cali));
}

bool enc_read(int *raw)
{
    const uint8_t reg = 0x0C;   // RAW ANGLE
    uint8_t d[2];
    if (i2c_master_transmit_receive(s_enc, &reg, 1, d, 2, 3) != ESP_OK) return false;
    *raw = ((d[0] & 0x0F) << 8) | d[1];
    return true;
}

void pwm_write(float a, float b, float c)
{
    const float duty[3] = {a, b, c};
    for (int i = 0; i < 3; i++) {
        float d = duty[i] < 0 ? 0 : duty[i] > 1 ? 1 : duty[i];
        uint32_t counts = (uint32_t)(d * PWM_MAX);
        if (counts > PWM_MAX - 1) counts = PWM_MAX - 1;
        // Centre the pulses, so the phases do not all switch on at the same instant
        ledc_set_duty_with_hpoint(LEDC_LOW_SPEED_MODE, i, counts, (PWM_MAX - counts) / 2);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, i);
    }
}

void drv_enable(bool on) { gpio_set_level(PIN_DRV_EN, on); }
bool drv_fault(void) { return gpio_get_level(PIN_NFAULT) == 0; }
void board_led(bool on) { gpio_set_level(PIN_LED, !on); }
void board_delay_ms(int ms) { vTaskDelay(pdMS_TO_TICKS(ms)); }

float board_read_vm(void)
{
    int sum = 0, mv = 0, good = 0;
    for (int i = 0; i < 4; i++)
        if (adc_oneshot_get_calibrated_result(s_adc, s_cali, VM_CHANNEL, &mv) == ESP_OK) { sum += mv; good++; }
    return good ? sum * 11.0f / (1000.0f * good) : 0;
}
