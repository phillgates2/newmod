#include <stdio.h>
#include "../src/game/bg_knife.h"

#define CHECK(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #condition); \
        return 1; \
    } \
} while (0)

int main(void)
{
    CHECK(BG_ThrowingKnifeSpeedForCharge(0, 0) == 720);
    CHECK(BG_ThrowingKnifeSpeedForCharge(99, 0) == 720);
    CHECK(BG_ThrowingKnifeSpeedForCharge(100, 0) == 840);
    CHECK(BG_ThrowingKnifeSpeedForCharge(899, 0) == 1680);
    CHECK(BG_ThrowingKnifeSpeedForCharge(900, 0) == 1800);
    CHECK(BG_ThrowingKnifeSpeedForCharge(2000, 0) == 1800);
    CHECK(BG_ThrowingKnifeSpeedForCharge(-1, 0) == 720);

    CHECK(BG_ThrowingKnifeSpeedForCharge(0, 1) == 612);
    CHECK(BG_ThrowingKnifeSpeedForCharge(900, 1) == 1530);
    CHECK(BG_ThrowingKnifeSpeedForCharge(0, 2) == 360);
    CHECK(BG_ThrowingKnifeSpeedForCharge(900, 2) == 900);
    CHECK(BG_ThrowingKnifeSpeedForCharge(900, 3) == 0);

    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(0.0f) == 0);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(19.9f) == 0);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(20.0f) == 1);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(1499.9f) == 74);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(1500.0f) == 75);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(1800.0f) == 75);
    CHECK(BG_ThrowingKnifeDamageForImpactSpeed(-20.0f) == 0);

    return 0;
}
