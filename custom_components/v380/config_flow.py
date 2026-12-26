"""Add a V380 camera, in Home Assistant's own dialog."""

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio

from .camera import (
    Camera,
    DoesNotAnswer,
    NotV380,
    Refused,
    WrongNumber,
    async_find_number,
    async_recognise,
)
from .const import CONF_NUMBER, DOMAIN

PASSWORD = {
    probatio.Required(CONF_PASSWORD): TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="new-password")
    )
}
ACCOUNT = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Required(CONF_USERNAME, default="admin"): TextSelector(
            TextSelectorConfig(autocomplete="off")
        ),
        **PASSWORD,
    }
)
NUMBER = probatio.Schema(
    {
        probatio.Required(CONF_NUMBER): NumberSelector(
            NumberSelectorConfig(min=1, max=2**32 - 1, mode=NumberSelectorMode.BOX)
        )
    }
)


class V380ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask where the camera is and its account, then its number if it hides it."""

    _account: dict[str, Any] | None = None
    _number: int | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address and the account."""
        if user_input is None:
            return self._ask_account()
        account = user_input | {CONF_HOST: user_input[CONF_HOST].strip()}
        # A number typed for this address is not asked twice.
        if (self._account or {}).get(CONF_HOST) != account[CONF_HOST]:
            self._number = None
        self._account = account
        return await self._async_log_in()

    async def async_step_number(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the number the camera did not give."""
        self._number = int(user_input[CONF_NUMBER])
        return await self._async_log_in(typed_number=True)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Ask for the password the camera now wants."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check the new password, then keep it."""
        entry = self._get_reauth_entry()
        error = None
        if user_input is not None:
            try:
                await Camera(**entry.data | user_input).async_log_in()
            except Refused, WrongNumber:
                error = "invalid_auth"
            except DoesNotAnswer, NotV380:
                error = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry, data=entry.data | user_input
                )
                # Before the dialog closes: the arrows work as soon as it says so.
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(PASSWORD),
            description_placeholders={"name": entry.title},
            errors={"base": error} if error else None,
        )

    async def _async_log_in(self, typed_number: bool = False) -> ConfigFlowResult:
        host = self._account[CONF_HOST]
        try:
            if self._number is None:
                self._number = await async_find_number(self.hass, host)
            if self._number is None:
                await async_recognise(host)
                return self._ask_number()
            await Camera(number=self._number, **self._account).async_log_in()
        except WrongNumber:
            self._number = None
            return self._ask_number("wrong_number" if typed_number else None)
        except Refused:
            return self._ask_account("invalid_auth")
        except NotV380:
            return self._ask_account("no_v380")
        except DoesNotAnswer:
            return self._ask_account("cannot_connect")
        await self.async_set_unique_id(str(self._number))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        return self.async_create_entry(
            # Not its number: Home Assistant names buttons after it, and logs names.
            title="V380",
            data=self._account | {CONF_NUMBER: self._number},
        )

    def _ask_account(self, error: str | None = None) -> ConfigFlowResult:
        known = (self._account or {}) | {CONF_PASSWORD: ""}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(ACCOUNT, known),
            errors={"base": error} if error else None,
        )

    def _ask_number(self, error: str | None = None) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="number",
            data_schema=NUMBER,
            errors={"base": error} if error else None,
        )
