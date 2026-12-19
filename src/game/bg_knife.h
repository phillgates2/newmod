/*
 * NewMod, Arena.ai Agent Mode, 2026-12-11: Jaymod-derived throwing-knife
 * charge bands, water adjustments and impact-speed damage, adapted to NewMod's
 * existing Pmove, predictable-event and ET_ITEM flows. Source references:
 * Jaymod 2.2.0, commit bbe44e0cca806d6b51260d48d4c11eab2b85bfe9,
 * src/bgame/bg_pmove.cpp and src/game/g_missile.cpp (G_MissileImpact).
 *
 * Jaymod source copyright 2005-2016 Bud Byrd and Mike Miscevic; see
 * licenses/Jaymod-LICENSE.txt and licenses/Apache-2.0.txt. Jaymod also
 * identifies original id SDK terms; see licenses/id-ET-SDK-License.rtf.
 * NewMod's modifications and the adaptation boundary are recorded in
 * PROVENANCE.md and CHANGES. License interaction remains under review; see
 * LEGAL.
 */
#ifndef BG_KNIFE_H
#define BG_KNIFE_H

#define KNIFECHARGETIME                 1000
#define KNIFE_THROW_CHARGE_INTERVAL     100
#define KNIFE_THROW_BASE_SPEED          600
#define KNIFE_THROW_SPEED_STEP          120
#define KNIFE_THROW_LEVELS              10
#define KNIFE_THROW_MIN_SPEED           360
#define KNIFE_THROW_MAX_SPEED           1800

/* Map the charge duration to Jaymod's ten 100 ms launch-speed bands. Water
 * levels one and two reduce speed; a fully submerged throw is rejected. */
static inline int BG_ThrowingKnifeSpeedForCharge(int chargeTime, int waterlevel)
{
    int level;
    int speed;

    if (chargeTime < 0) {
        chargeTime = 0;
    } else if (chargeTime > KNIFECHARGETIME) {
        chargeTime = KNIFECHARGETIME;
    }

    level = chargeTime / KNIFE_THROW_CHARGE_INTERVAL;
    if (level >= KNIFE_THROW_LEVELS) {
        level = KNIFE_THROW_LEVELS - 1;
    }

    speed = KNIFE_THROW_BASE_SPEED + (level + 1) * KNIFE_THROW_SPEED_STEP;
    if (waterlevel == 1) {
        speed = speed * 85 / 100;
    } else if (waterlevel == 2) {
        speed = speed / 2;
    } else if (waterlevel >= 3) {
        return 0;
    }

    return speed;
}

/* Preserve Jaymod's floor(impact speed / 20), capped at 75, without casting
 * non-positive, NaN or arbitrarily large inputs to int. */
static inline int BG_ThrowingKnifeDamageForImpactSpeed(float impactSpeed)
{
    if (!(impactSpeed > 0.0f)) {
        return 0;
    }
    if (impactSpeed >= 1500.0f) {
        return 75;
    }
    return (int)(impactSpeed / 20.0f);
}

#endif /* BG_KNIFE_H */
