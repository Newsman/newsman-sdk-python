# This file is generated from the NewsMAN OpenAPI spec by tools/generate.py.
# Do not edit it by hand: change the generator and run "uv run tools/generate.py".

from __future__ import annotations

import datetime
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol

from .._not_given import NOT_GIVEN, NotGiven

if TYPE_CHECKING:
    from ..types import (
        ImportStatus,
        MailingList,
        Newsletter,
        Segment,
        SendResult,
        Subscriber,
        SubscriberEvent,
        SubscriberSearchResult,
        TransactionalEvent,
    )


class AsyncApiCaller(Protocol):
    """What the generated classes need from the client."""

    async def call(self, operation: str, params: Mapping[str, Any] | None = None, /) -> Any: ...

    async def call_csv(self, operation: str, params: Mapping[str, Any] | None = None, /) -> str: ...


class AsyncAbtestApi:
    """The "abtest" namespace of the NewsMAN API: a/B test campaigns and variants.

    Reached through ``newsman.abtest``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def create_variant(
        self,
        *,
        newsletter_id: int | str,
        html: str | bool,
        text: str | bool,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> int:
        """Creates a newsletter variant (part of AB Test).

        API operation: abtest.createVariant (POST)

        :param newsletter_id: The parent newsletter_id for which this variant is created
        :param html: The html content of the variant. If false or empty, it will use the parent
            content.
        :param text: The text alternative of the variant. If false or empty, it will use the
            parent content.
        :param props: Hash array with variant props. Allowed keys are: - `encoding` - the default
            encoding of this variant (default is utf-8). optional - `subject` - the variant subject, a
            string of 3 to 500 characters, counted after conversion to the variant's encoding. if
            missing it will use the parent value. optional - `from_name` - the variant from name, a
            non-empty string. if missing it will use the parent value. optional - `from_email` - the
            variant from email, a sender the list may send from. if missing it will use the parent
            value. optional
        :returns: The ID of the new variant, which is itself a newsletter ID
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 133: Subject length cannot exceed 500 characters. / Subject must have at least 3
              characters.
            - 205: Could not update newsletter prop for newsletter: %s.
            - 206: Prop encoding must be a string / Prop from_email must be a valid email address /
              Prop from_email uses a forbidden domain / ...
            - 501: Subject key present in props but value is empty
            - 502: This newsletter_id %s is already a variant of another newsletter.
            - 1314: Can only create variant on unconfirmed newsletter
            - 1317: Prop from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "abtest.createVariant",
            {
                "newsletter_id": newsletter_id,
                "html": html,
                "text": text,
                "props": props,
            },
        )

        return result

    async def delete_variant(
        self,
        *,
        newsletter_id: int | str,
        variant_id: int | str,
    ) -> bool:
        """Deletes a test variant.

        API operation: abtest.deleteVariant (POST)

        :param newsletter_id: The parent newsletter_id
        :param variant_id: The variant id to be deleted
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 502: This newsletter_id %s is already a variant of another newsletter.
            - 503: No variant with id %s found for newsletter %s.
            - 504: This variant is not editable.
            - 1314: Can only delete variant of unconfirmed newsletter

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "abtest.deleteVariant",
            {
                "newsletter_id": newsletter_id,
                "variant_id": variant_id,
            },
        )

        return result

    async def get_test_props(
        self,
        *,
        newsletter_id: int | str,
    ) -> Any:
        """Returns the current Newsletter AB Test properties.

        API operation: abtest.getTestProps (GET)

        :param newsletter_id: The ID of the list for which to get the ips
        :returns: The test properties that are set; each key appears only once it has been set,
            and an empty array comes back when none is set
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 502: This newsletter_id %s is already a variant of another newsletter.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Any = await self._caller.call(
            "abtest.getTestProps",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def get_variant(
        self,
        *,
        newsletter_id: int | str,
        variant_id: int | str,
    ) -> dict[str, Any]:
        """Returns specific variant of this test.

        API operation: abtest.getVariant (GET)

        :param newsletter_id: The parent newsletter_id
        :param variant_id: The variant id
        :returns: The variant's content, with the subject and sender set on it
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 502: This newsletter_id %s is already a variant of another newsletter.
            - 503: No variant with id %s found for newsletter %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "abtest.getVariant",
            {
                "newsletter_id": newsletter_id,
                "variant_id": variant_id,
            },
        )

        return result

    async def get_variants_ids(
        self,
        *,
        newsletter_id: int | str,
    ) -> list[Any]:
        """Returns an array with the variants ids.

        API operation: abtest.getVariantsIds (GET)

        :param newsletter_id: The ID of the newsletter for which to get the variants ids
        :returns: The IDs of the test's variants, in ascending order
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 502: This newsletter_id %s is already a variant of another newsletter.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "abtest.getVariantsIds",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def set_test_props(
        self,
        *,
        newsletter_id: int | str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the AB Test properties.

        API operation: abtest.setTestProps (POST)

        :param newsletter_id: The parent newsletter_id
        :param props: Hash array with test properties. Allowed keys are: - `test_duration` - the
            duration which we wait after the test was sent in order to pick a winner. value is
            specified in minutes. required - `winner_method` - the winner detection method. Can be:
            open, click, manual. open for open rate, click for click rate, manual for manual
            selection. required - `test_group_size` - the size (percent) of the test group. required
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 206: test_duration must be a number and bigger than 0 / test_group_size must be
              between 0 and 100% / winner_method must be one of: open, click or manual
            - 207: Missing required property: %s
            - 502: This newsletter_id %s is already a variant of another newsletter.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "abtest.setTestProps",
            {
                "newsletter_id": newsletter_id,
                "props": props,
            },
        )

        return result

    async def set_winner(
        self,
        *,
        newsletter_id: int | str,
        variant_id: int | str,
    ) -> bool:
        """Sets a TEST winner.

        API operation: abtest.setWinner (POST)

        :param newsletter_id: The parent newsletter_id
        :param variant_id: The variant id of the winner
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 502: This newsletter_id %s is already a variant of another newsletter.
            - 503: No variant with id %s found for newsletter %s.
            - 505: This newsletter_id %s already has a winner.
            - 507: Cannot set winner for this newsletter.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "abtest.setWinner",
            {
                "newsletter_id": newsletter_id,
                "variant_id": variant_id,
            },
        )

        return result


class AsyncAutomationApi:
    """The "automation" namespace of the NewsMAN API: automation workflows and their statistics.

    Reached through ``newsman.automation``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def all(
        self,
        *,
        list_id: int | str,
        name: str,
        type: str,
        status: int | str | bool,
        start_date: str | datetime.date | bool,
        stop_date: str | datetime.date | bool,
    ) -> list[Any]:
        """Returns a list of workflows with name $name, type $type, status $status updated between
        $start_date, $stop_date (inclusive).

        API operation: automation.all (GET)

        :param list_id: The ID of the list for which to get the workflows
        :param name: The name of the workflow
        :param type: Type of workflow can be: - `all` - all workflows - `sub_date` -
            `newsletter_view` - `newsletter_click` - `advanced` - `unsub` - `manual` -
            `ecommerce_cart_update` - `ecommerce_order_completed` - `ecommerce_product_view` -
            `segment_add` - `segment_remove` - `productalert_stock` - `productalert_price`
        :param status: Status of workflow can be (case-insensitive): - `all`, `any`, `null` or
            empty - all workflows - `0`, `false` or `inactive` - inactive workflows - `1`, `true`,
            `active` or any other value - active workflows
        :param start_date: Start of the period between which the workflow was updated: a date
            (YYYY-MM-DD, optionally with a time) or a Unix timestamp. A value made only of digits is
            read as a timestamp. False, null, 0 or empty - no limit. Any other value is refused (error
            137).
        :param stop_date: End of the period between which the workflow was updated: a date
            (YYYY-MM-DD, optionally with a time) or a Unix timestamp. A date sent as YYYY-MM-DD
            includes that whole day. A value made only of digits is read as a timestamp. False, null,
            0 or empty - no limit. Any other value is refused (error 137).
        :returns: Array with workflows. Each array item is a hash with keys: workflow_id, list_id,
            name, type, key, key_recurrent, recurrence, modified_at, status, version, stats,
            preview_link, preview_images, allow_reprocess, allow_import_process, workflow_frequency,
            workflow_frequency_days
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 137: Invalid date/time
            - 13001: Invalid workflow type

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "automation.all",
            {
                "list_id": list_id,
                "name": name,
                "type": type,
                "status": status,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def get_workflow(
        self,
        *,
        workflow_id: str,
    ) -> list[Any] | dict[str, Any]:
        """Returns data for the specified workflow.

        API operation: automation.getWorkflow (GET)

        :param workflow_id: The ID of the workflow for which to get the data
        :returns: struct Key/Value Array containing the keys: workflow_id, list_id, name, type,
            key, key_recurrent, recurrence, modified_at, status, version, stats, preview_link,
            preview_images, allow_reprocess, allow_import_process, workflow_frequency,
            workflow_frequency_days
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 13003: Workflow not found

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "automation.getWorkflow",
            {
                "workflow_id": workflow_id,
            },
        )

        return result

    async def set_workflow_status(
        self,
        *,
        workflow_id: str,
        status: int | str,
    ) -> bool:
        """Sets the status for a workflow.

        API operation: automation.setWorkflowStatus (POST)

        :param workflow_id: The ID of the workflow for which to update the status
        :param status: The status of the workflow: 0 (inactive) or 1 (active)
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 13002: This workflow cannot be activated: %s
            - 13003: Workflow not found
            - 13005: Workflow is locked by an in-progress AI assistant apply operation, please retry
              shortly

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "automation.setWorkflowStatus",
            {
                "workflow_id": workflow_id,
                "status": status,
            },
        )

        return result

    async def stats(
        self,
        *,
        list_id: int | str,
        workflow_ids: str | bool | Sequence[Any] | NotGiven = NOT_GIVEN,
        trigger_id: int | str | bool | NotGiven = NOT_GIVEN,
        start_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
        month: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> list[Any]:
        """Returns stats, grouped by days, for workflows between $start_date, $stop_date (inclusive).

        Returns stats, grouped by days, for workflows between $start_date, $stop_date (inclusive)

        This method can also deliver its result as a CSV file: request `/v2/automation/stats.csv` -
        same parameters, same data, returned as a file attachment instead of a JSON body. Errors
        still return as JSON.

        API operation: automation.stats (GET)

        :param list_id: The ID of the list for which to get the workflows
        :param workflow_ids: Optional, ids to filter stats from certain workflows (array or string
            with comma-separated ids). If missing stats will be fetched for all the workflows in the
            list.
        :param trigger_id: Optional, the id of a specific workflow trigger for which to filter the
            stats; requires workflow_ids (error 13006 otherwise)
        :param start_date: Optional, Start of the period for which to fetch the stats
        :param stop_date: Optional, End of the period for which to fetch the stats
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :param month: Optional, the period is defined by the month (eg: 5 or 2025-05). Can be used
            as an alternative for start_date and stop_date
        :returns: Array with stats grouped by days. Each array item represents stats for a date
            and is a hash with keys: date, sends_unique, sends_total, opens_unique, opens_total,
            clicks_unique, clicks_total, purchase_count, purchases_value_ron, purchases_value_eur,
            purchase_count_ron, purchase_count_eur, bounce_total, unsub_total, spam_total, events_ok,
            events_failed, conditions_ok, conditions_failed, actions_ok, actions_failed, currency,
            formatted_revenue_ron, formatted_revenue_eur, purchases_value_aov_ron,
            formatted_value_aov_ron, purchases_value_aov_eur, formatted_value_aov_eur,
            opens_unique_percent, clicks_unique_percent
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 13003: workflow list mismatch
            - 13006: trigger_id requires workflow_ids
            - 14001: The period interval must be max 90 days
            - 14002: The period interval is invalid

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "automation.stats",
            {
                "list_id": list_id,
                "workflow_ids": workflow_ids,
                "trigger_id": trigger_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "days": days,
                "month": month,
            },
        )

        return result

    async def stats_csv(
        self,
        *,
        list_id: int | str,
        workflow_ids: str | bool | Sequence[Any] | NotGiven = NOT_GIVEN,
        trigger_id: int | str | bool | NotGiven = NOT_GIVEN,
        start_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
        month: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> str:
        """Returns stats, grouped by days, for workflows between $start_date, $stop_date (inclusive),
        as CSV text.

        Returns stats, grouped by days, for workflows between $start_date, $stop_date (inclusive)

        This method can also deliver its result as a CSV file: request `/v2/automation/stats.csv` -
        same parameters, same data, returned as a file attachment instead of a JSON body. Errors
        still return as JSON.

        API operation: automation.stats (GET), CSV output

        :param list_id: The ID of the list for which to get the workflows
        :param workflow_ids: Optional, ids to filter stats from certain workflows (array or string
            with comma-separated ids). If missing stats will be fetched for all the workflows in the
            list.
        :param trigger_id: Optional, the id of a specific workflow trigger for which to filter the
            stats; requires workflow_ids (error 13006 otherwise)
        :param start_date: Optional, Start of the period for which to fetch the stats
        :param stop_date: Optional, End of the period for which to fetch the stats
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :param month: Optional, the period is defined by the month (eg: 5 or 2025-05). Can be used
            as an alternative for start_date and stop_date
        :returns: The CSV text
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 13003: workflow list mismatch
            - 13006: trigger_id requires workflow_ids
            - 14001: The period interval must be max 90 days
            - 14002: The period interval is invalid

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        return await self._caller.call_csv(
            "automation.stats",
            {
                "list_id": list_id,
                "workflow_ids": workflow_ids,
                "trigger_id": trigger_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "days": days,
                "month": month,
            },
        )


class AsyncCouponsApi:
    """The "coupons" namespace of the NewsMAN API: coupon sets and codes.

    Reached through ``newsman.coupons``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def add_coupon(
        self,
        *,
        list_id: int | str,
        name: str,
        status: int | str,
        type: str,
        type_data: Sequence[Any] | Mapping[str, Any],
        expire: str | bool | Sequence[Any] | Mapping[str, Any],
    ) -> dict[str, Any]:
        """Returns an array containing the data of the inserted coupon.

        API operation: coupons.addCoupon (POST)

        :param list_id: The ID of the list to which the coupon will be added
        :param name: The name of the coupon which will be added
        :param status: The status of the coupon (1 for active, 0 for inactive)
        :param type: The type of the coupon. It can be import or api
        :param type_data: Array containing parameters related to the coupon type. If the type is
            import, the allowed keys are: notify_drops_below (int, when the number of codes drops
            below this limit, a notification will be sent), notify_drops_email (when there aren't
            enough codes available, the notification will be sent to these emails. It can be array or
            string - comma separated emails). If the type is api, the allowed keys are: api_url (the
            webhook url), api_prefix (the prefix for the codes, may be empty), discount_type (percent,
            fixed or free_shipping), discount_percent (the discount percentage value if the discount
            type is percent), discount_fixed (the value of the fixed discount if the type is fixed),
            minimum_purchase_amount (the minimum purchase amount for which the codes may be applied),
            regen_min_count_below (when the number of codes drops below this limit, new codes will be
            generated), regen_codes_count (the number of codes to be generated when there are not
            enough available codes), regen_codes_batch_size (how many codes should be generated per
            call), api_currency (RON or EUR or empty / null)
        :param expire: When should the codes of this coupon expire (after import or API generate).
            You may send an empty string, or null, or false for no expiration. If the codes should
            expire, send an array with the following keys: expire_type (days, hours or date) and
            expire_value (int or string). If expire_type is days or hours, expire_value should be the
            number of days or hours at which the code expires after generation (int). If expire_type
            is date, expire_value should be a date in YYYY-MM-DD format.
        :returns: struct Array containing the data of the inserted coupon
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15007: free_shipping discount_type is not supported for gomag coupons / invalid api
              discount_type / invalid api_currency / ...
            - 15008: another coupon exists with this name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "coupons.addCoupon",
            {
                "list_id": list_id,
                "name": name,
                "status": status,
                "type": type,
                "type_data": type_data,
                "expire": expire,
            },
        )

        return result

    async def clear_coupon_codes(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
    ) -> bool:
        """Schedules the clearing of codes for a coupon.

        API operation: coupons.clearCouponCodes (POST)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon for which to clear codes
        :returns: boolean True if the codes clearing process was scheduled, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15004: There is already an operation running for this coupon: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "coupons.clearCouponCodes",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
            },
        )

        return result

    async def delete_coupon(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
    ) -> bool:
        """Schedules the deletion of a coupon.

        API operation: coupons.deleteCoupon (POST)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon which will de deleted
        :returns: boolean True if the delete process was scheduled, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15004: There is already an operation running for this coupon: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "coupons.deleteCoupon",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
            },
        )

        return result

    async def generate_coupon_codes(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
        total_to_generate: int | str | bool,
    ) -> bool:
        """Schedules the generation of codes for a coupon.

        API operation: coupons.generateCouponCodes (POST)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon for which to generate codes
        :param total_to_generate: The number of codes to generate. You may set 0 or false to use
            the default settings of the coupon.
        :returns: boolean True if the codes generation process was scheduled, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15003: The coupon is not of type: %s
            - 15004: There is already an operation running for this coupon: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "coupons.generateCouponCodes",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
                "total_to_generate": total_to_generate,
            },
        )

        return result

    async def get_by_name(
        self,
        *,
        list_id: int | str,
        name: str,
    ) -> dict[str, Any]:
        """Returns an array containing the data of a coupon, by name, from the list.

        API operation: coupons.getByName (GET)

        :param list_id: The ID of the list to which the coupon belongs
        :param name: The ID of the coupon for which to fetch the data by name
        :returns: struct Array with data of a cupon, by name
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with name: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "coupons.getByName",
            {
                "list_id": list_id,
                "name": name,
            },
        )

        return result

    async def get_coupon(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
    ) -> dict[str, Any]:
        """Returns an array containing the data of a coupon from the list.

        API operation: coupons.getCoupon (GET)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon for which to fetch the data
        :returns: struct Array with data of a cupon
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "coupons.getCoupon",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
            },
        )

        return result

    async def get_coupon_codes(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
        filter: bool | Sequence[Any] | Mapping[str, Any],
        start: int | str,
        limit: int | str,
    ) -> list[Any]:
        """Returns an Array containing the codes of the coupon.

        Returns an Array containing the codes of the coupon. Each array item is a hash with keys:
        code, created_at, expires_at, sent, subscriber_id, email, newsletter_id, form_id

        API operation: coupons.getCouponCodes (GET)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon for which to return the codes
        :param filter: Key / value array through which the codes can be filtered. The available
            keys are: code, status (any, available, sent, expired), sent_to (string email). You may
            set this parameter to false or an empty array if you do not wish to filter codes
        :param start: The page number to start. Defaults to first page (start = 1).
        :param limit: The number of results to return per page. Defaults to 100. Upper limit is
            20000.
        :returns: Array containing the codes of the coupon. Each array item is a hash with keys:
            code, created_at, expires_at, sent, subscriber_id, email, newsletter_id, form_id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15001: start or limit param invalid

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "coupons.getCouponCodes",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
                "filter": filter,
                "start": start,
                "limit": limit,
            },
        )

        return result

    async def get_coupons(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns coupons for a list.

        API operation: coupons.getCoupons (GET)

        :param list_id: The ID of the list for which to get the coupons
        :returns: array Array with coupons
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "coupons.getCoupons",
            {
                "list_id": list_id,
            },
        )

        return result

    async def import_coupon_codes(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
        codes: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Schedules the import of codes for a coupon.

        API operation: coupons.importCouponCodes (POST)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon for which to import codes
        :param codes: The number of codes to generate. You may send up to 20000 codes per call.
        :returns: boolean True if the codes import process was scheduled, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15003: The coupon is not of type: %s
            - 15004: There is already an operation running for this coupon: %s
            - 15005: No codes were sent
            - 15006: At most 20000 codes can be sent per call

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "coupons.importCouponCodes",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
                "codes": codes,
            },
        )

        return result

    async def update_coupon(
        self,
        *,
        list_id: int | str,
        coupon_id: str,
        status: int | str,
        type_data: bool | Sequence[Any] | Mapping[str, Any],
        expire: str | bool | Sequence[Any] | Mapping[str, Any],
    ) -> dict[str, Any]:
        """Returns an array containing the data of the updated coupon.

        API operation: coupons.updateCoupon (POST)

        :param list_id: The ID of the list to which the coupon belongs
        :param coupon_id: The ID of the coupon which is to be updated
        :param status: The status of the coupon (1 for active, 0 for inactive). You may send null
            or false to keep the current status.
        :param type_data: Array containing parameters related to the coupon type. If the type is
            import, the allowed keys are: notify_drops_below (int, when the number of codes drops
            below this limit, a notification will be sent), notify_drops_email (when there aren't
            enough codes available, the notification will be sent to these emails. It can be array or
            string - comma separated emails). If the type is api, the allowed keys are: api_url (the
            webhook url), api_prefix (the prefix for the codes, may be empty), discount_type (percent,
            fixed or free_shipping), discount_percent (the discount percentage value if the discount
            type is percent), discount_fixed (the value of the fixed discount if the type is fixed),
            minimum_purchase_amount (the minimum purchase amount for which the codes may be applied),
            regen_min_count_below (when the number of codes drops below this limit, new codes will be
            generated), regen_codes_count (the number of codes to be generated when there are not
            enough available codes), regen_codes_batch_size (how many codes should be generated per
            call), api_currency (RON or EUR or empty / null). You may send null or false to keep the
            current data.
        :param expire: When should the codes of this coupon expire (after import or API generate).
            You may send an empty string, or null, or false for no expiration. If the codes should
            expire, send an array with the following keys: expire_type (days, hours or date) and
            expire_value (int or string). If expire_type is days or hours, expire_value should be the
            number of days or hours at which the code expires after generation (int). If expire_type
            is date, expire_value should be a date in YYYY-MM-DD format. You may send null or false to
            keep the current data.
        :returns: struct Array containing the data of the updated coupon
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such coupon with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 15007: free_shipping discount_type is not supported for gomag coupons / invalid api
              discount_type / invalid api_currency / ...
            - 15008: another coupon exists with this name
            - 15002: this coupon is no longer available

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "coupons.updateCoupon",
            {
                "list_id": list_id,
                "coupon_id": coupon_id,
                "status": status,
                "type_data": type_data,
                "expire": expire,
            },
        )

        return result


class AsyncDownloadApi:
    """The "download" namespace of the NewsMAN API: exports and downloadable reports.

    Reached through ``newsman.download``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def bounced(
        self,
        *,
        list_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with all the
        bounced users of this list, subscribed or not.

        API operation: download.bounced (GET)

        :param list_id: The ID of the list for which to get the bounced users
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.bounced",
            {
                "list_id": list_id,
            },
        )

        return result

    async def newsletter_bounced(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which bounced from this newsletter.

        API operation: download.newsletterBounced (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Only bounces on or after this date are listed, as YYYY-MM-DD
        :param stop_date: Only bounces on or before this date are listed, as YYYY-MM-DD
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterBounced",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def newsletter_clicked(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which clicked this newsletter.

        API operation: download.newsletterClicked (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Required but not used: the file lists every subscriber who clicked the
            newsletter, whatever the date
        :param stop_date: Required but not used, like `start_date`
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterClicked",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def newsletter_reported_spam(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which reported spam from this newsletter.

        API operation: download.newsletterReportedSpam (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Only spam reports on or after this date are listed, as YYYY-MM-DD
        :param stop_date: Required but not used: the period has no end date
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterReportedSpam",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def newsletter_sent(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which received this newsletter.

        API operation: download.newsletterSent (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Required but not used: the file lists every subscriber who received the
            newsletter, whatever the date
        :param stop_date: Required but not used, like `start_date`
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterSent",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def newsletter_unsubscribes(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which unsubscribed from this newsletter.

        API operation: download.newsletterUnsubscribes (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Only unsubscribes on or after this date are listed, as YYYY-MM-DD
        :param stop_date: Required but not used: the period has no end date
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterUnsubscribes",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def newsletter_viewed(
        self,
        *,
        list_id: int | str,
        newsletter_id: int | str,
        start_date: int | str | datetime.date,
        stop_date: int | str | datetime.date,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users
        which viewed this newsletter.

        API operation: download.newsletterViewed (GET)

        :param list_id: The ID of the list that contains the newsletter for which to get the users
        :param newsletter_id: The ID of the newsletter for which to get the users; it must be a
            newsletter of `list_id`, otherwise error 131 is returned
        :param start_date: Required but not used: the file lists every subscriber who viewed the
            newsletter, whatever the date
        :param stop_date: Required but not used, like `start_date`
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 131: No such newsletter with ID: %s.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.newsletterViewed",
            {
                "list_id": list_id,
                "newsletter_id": newsletter_id,
                "start_date": start_date,
                "stop_date": stop_date,
            },
        )

        return result

    async def reported_spam(
        self,
        *,
        list_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users of
        this list which reported newsletters as spam.

        API operation: download.reported_spam (GET)

        :param list_id: The ID of the list for which to get the users of this list which reported
            newsletters as spam
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.reported_spam",
            {
                "list_id": list_id,
            },
        )

        return result

    async def search(
        self,
        *,
        list_id: int | str,
        criteria: Mapping[str, Any],
        options: Mapping[str, Any],
    ) -> str:
        """Returns a download link to a CSV file with the users of this list matching your search
        criteria.

        API operation: download.search (GET)

        :param list_id: The ID of the list for which to get the users
        :param criteria: The status filters, a hash array with one or more of: -
            `subscribe_status`: 1 for subscribed, 0 for unsubscribed, `"any"` for both; default: 1 -
            `bounce_status`: 1 for bounced, 0 for not bounced, `"any"` for both; default: 0 -
            `active_status`: 1 for active, 0 for inactive (deactivated after delivery errors or by an
            administrator), `"any"` for both; default: 1 A key left out takes its default, so an empty
            hash array returns the subscribed, not bounced, active subscribers, as the subscriber
            listing does. Guests and anonymised subscribers are never included.
        :param options: The link options, a hash array with one or more of: - `ips`: array (or
            comma separated string) of the IPv4 or IPv6 addresses the link works from (an IPv6 address
            may be written in any valid form); blank entries are skipped, and any other entry that is
            not a valid address is refused with error 122; default, or when it holds no address: the
            calling IP - `expire_seconds`: how many seconds the link works, at most 604800 (7 days); a
            value below 600 is raised to 600; a negative value or text that is not a number is refused
            with error 12; default, or when empty: 604800 Send an empty hash array for the defaults.
        :returns: The download link of the CSV file. It works only from the IPs in `options.ips`
            (the calling IP when none is given), for `options.expire_seconds` (7 days when not sent)
            and at most 100 downloads; after that it answers 404. The file is built when the link is
            opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: expire_seconds cannot be negative / expire_seconds must be a number of seconds
            - 122: Invalid IP received %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.search",
            {
                "list_id": list_id,
                "criteria": criteria,
                "options": options,
            },
        )

        return result

    async def segment(
        self,
        *,
        segment_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the
        subscribed users of this list segment (active and not bounced).

        API operation: download.segment (GET)

        :param segment_id: The ID of the segment for which to get the users
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.segment",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def subscribed(
        self,
        *,
        list_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the
        subscribed users of this list (active and not bounced).

        API operation: download.subscribed (GET)

        :param list_id: The ID of the list for which to get the subscribed users
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.subscribed",
            {
                "list_id": list_id,
            },
        )

        return result

    async def unsubscribed(
        self,
        *,
        list_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with the users who
        unsubcribed from newsletters unsubscribe links.

        API operation: download.unsubscribed (GET)

        :param list_id: The ID of the list for which to get the unsubscribed users
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.unsubscribed",
            {
                "list_id": list_id,
            },
        )

        return result

    async def unsubscribed_all(
        self,
        *,
        list_id: int | str,
    ) -> str:
        """Returns a download link to a CSV file, valid for 1h, from your current IP with all the
        unsubscribers users in this list, regardless of unsubscribe method.

        API operation: download.unsubscribed_all (GET)

        :param list_id: The ID of the list for which to get the unsubscribed users
        :returns: The download link of the CSV file. It works only from the IP that called the
            API, for 1 hour and at most 100 downloads; after that it answers 404. The file is built
            when the link is opened.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 701: Download not allowed for this account

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "download.unsubscribed_all",
            {
                "list_id": list_id,
            },
        )

        return result


class AsyncDraftApi:
    """The "draft" namespace of the NewsMAN API: draft campaigns.

    Reached through ``newsman.draft``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def get_draft_info(
        self,
        *,
        draft_id: str,
    ) -> dict[str, Any]:
        """Returns a hash array with the info of a draft.

        API operation: draft.getDraftInfo (GET)

        :param draft_id: The ID of the draft for which to get the info
        :returns: struct key = value array
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such draft with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "draft.getDraftInfo",
            {
                "draft_id": draft_id,
            },
        )

        return result

    async def get_parse_draft_html_handlebars(
        self,
        *,
        list_id: int | str,
        draft_id: str,
        compile_params: Sequence[Any] | Mapping[str, Any],
    ) -> dict[str, Any]:
        """Parses the HTML code of a draft through Handlebars and returns the HTML code and the compile
        parameters.

        API operation: draft.getParseDraftHTMLHandlebars (POST)

        :param list_id: The ID of the list in which the draft belongs
        :param draft_id: The ID of the draft for which to parse the HTML code with Handlebars
        :param compile_params: The parameters for the Handlebars compilation of the HTML code, as
            an object of names and values; an empty object is accepted and leaves every placeholder
            blank
        :returns: struct array with the parsed html and the compile params
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such draft with ID: %s.
            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 12001: Could not find the DRAFT HTML code / Could not parse the HTML with Handlebars:
              %s / Invalid compile params

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "draft.getParseDraftHTMLHandlebars",
            {
                "list_id": list_id,
                "draft_id": draft_id,
                "compile_params": compile_params,
            },
        )

        return result


class AsyncFeedsApi:
    """The "feeds" namespace of the NewsMAN API: product feeds and product groups.

    Reached through ``newsman.feeds``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def add_feed_products(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        product_ids: Sequence[Any] | Mapping[str, Any],
        ignore_missing: int | str,
    ) -> int:
        """Adds products to a fixed type feed.

        API operation: feeds.addFeedProducts (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the fixed type feed in which the products are to be added
        :param product_ids: Array containing the ids of the products to be added to the feed. The
            products must also exist in a dymamic type feed. Fixed feeds are selections of products.
        :param ignore_missing: If you specify ids of products which do not exist in other feeds,
            an error will be returned. Set the value 1 for this parameter to ignore missing products.
        :returns: int The new count of products in the feed
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s
            - 1810: The feed is not of the type fixed
            - 1811: No valid product ids were sent
            - 1812: Please send max 5000 products at once
            - 1815: Could not add products: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "feeds.addFeedProducts",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "product_ids": product_ids,
                "ignore_missing": ignore_missing,
            },
        )

        return result

    async def add_product_group_to_list(
        self,
        *,
        list_id: int | str,
        name: str,
        status: int | str,
        feeds_ids: Sequence[Any] | Mapping[str, Any],
        sort_by: str,
        filters: Sequence[Any] | Mapping[str, Any],
    ) -> str:
        """Adds a product group to a list.

        API operation: feeds.addProductGroupToList (POST)

        :param list_id: The ID of the list for which to add the product group
        :param name: The name of the product group
        :param status: The status of the product group. 1 for active, 0 for inactive
        :param feeds_ids: Array containing the ids of the feeds from which the product group
            fetches data
        :param sort_by: The method by which the product group will sort the products (which
            products will be displayed first), Allowed values are: - `newest` - the newest products in
            the feed - `random` - in random order - `top_sell_value` - The most sold products from the
            website by value - `top_sell_qty` - The most sold products from the website by quantity -
            `top_viewed_site` - The most viewed products from the website - `most_viewed_user` - The
            most viewed products for each specific user - `most_purchased_user` - The most purchased
            products for each specific user
        :param filters: Hash array with filters that the product group can apply to products.
            Allowed keys are: - `product` - filters related to the product attributes - hash / array
            with the following keys allowed: name, url, price (array with keys start and stop),
            categories (array), in_stock (true or false) - `e-commerce` - e-commerce related filters -
            hash / array with the following keys allowed: no_purchases (hash / array with keys: start,
            stop), qty_purchased (hash / array with keys: start, stop), value_purchased (hash / array
            with keys: start / stop), action_date (the date that the action refers to - can either be
            an array with keys start and stop (interval) or a string from the following values: today,
            yesterday, last_7_days, current_month, last_month, last_30_days, last_3_months,
            last_6_months, last_year, last_24_months, current_year, previous_year)
        :returns: string The id of the newly added group
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1819: Invalid product group sort_by value: %s
            - 1820: Another product group with this name already exists
            - 1821: Could not save product group
            - 1830: Invalid value for param name / Missing feeds
            - 1831: One of the specified feeds was not found or is not active / One of the specified
              feeds was not found or is not active: %s / Please choose feeds belonging to a single
              website
            - 1832: May not add an active status product group in an inactive list
            - 1833: If specifying a price filter, both (start and stop) values must be sent / If
              using an action_date interval, please send both dates / If using an action_date
              interval, please send valid YYYY-MM-DD dates / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "feeds.addProductGroupToList",
            {
                "list_id": list_id,
                "name": name,
                "status": status,
                "feeds_ids": feeds_ids,
                "sort_by": sort_by,
                "filters": filters,
            },
        )

        return result

    async def delete_feed(
        self,
        *,
        list_id: int | str,
        feed_id: str,
    ) -> bool:
        """Deletes a feed from a list.

        API operation: feeds.deleteFeed (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the feed which is to be deleted
        :returns: boolean True if deleting was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s
            - 1817: Could not delete feed

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.deleteFeed",
            {
                "list_id": list_id,
                "feed_id": feed_id,
            },
        )

        return result

    async def delete_product_group(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
    ) -> bool:
        """Deletes a product group from a list.

        API operation: feeds.deleteProductGroup (POST)

        :param list_id: The ID of the list to which the product group belongs
        :param product_group_id: The ID of the product group which is to be deleted
        :returns: boolean True if deleting was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1823: No such group with ID: %s
            - 1828: Could not delete product group

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.deleteProductGroup",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
            },
        )

        return result

    async def get_feed(
        self,
        *,
        list_id: int | str,
        feed_id: str,
    ) -> dict[str, Any]:
        """Returns an array containing the data of a feed from the list.

        API operation: feeds.getFeed (GET)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the feed for which to fetch the data
        :returns: struct Array with data of a feed
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "feeds.getFeed",
            {
                "list_id": list_id,
                "feed_id": feed_id,
            },
        )

        return result

    async def get_feed_products(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        options: int | str | Sequence[Any] | Mapping[str, Any],
        start: int | str,
        limit: int | str,
    ) -> list[Any]:
        """Returns the products of a feed (max 5000 at once).

        API operation: feeds.getFeedProducts (GET)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The Feed from which to return the products
        :param options: Options array, the following keys are allowed: fetch_description (0 or 1).
            For no options send an empty array or null or empty string
        :param start: From where to start the pagination (0 for first product)
        :param limit: The number of products to return (max 5000 at once)
        :returns: array Array with products of a feed (max 5000 at once)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1801: Invalid start or limit param / Limit must be between 1 and 5000
            - 1808: No such feed with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "feeds.getFeedProducts",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "options": options,
                "start": start,
                "limit": limit,
            },
        )

        return result

    async def get_feeds(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns feeds for a list.

        API operation: feeds.getFeeds (GET)

        :param list_id: The ID of the list for which to get the feeds
        :returns: array Array with feeds
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "feeds.getFeeds",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_product_group(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
    ) -> dict[str, Any]:
        """Returns an array containing the data of a product group from the list.

        API operation: feeds.getProductGroup (GET)

        :param list_id: The ID of the list to which the product group belongs
        :param product_group_id: The ID of the product group for which to fetch the data
        :returns: struct Array with data of a product group
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1823: No such product group with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "feeds.getProductGroup",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
            },
        )

        return result

    async def get_product_group_products(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
        options: int | str | Sequence[Any] | Mapping[str, Any],
    ) -> list[Any]:
        """Returns the products of a product group (a product group may contain a maximum of 100
        products).

        API operation: feeds.getProductGroupProducts (GET)

        :param list_id: The ID of the list to which the feed belongs
        :param product_group_id: The product group from which to return the products
        :param options: Options array, the following keys are allowed: fetch_description (0 or 1).
            For no options send an empty array or null or empty string
        :returns: array Array with products of a product group (a product group may contain a
            maximum of 100 products)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1823: No such group with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "feeds.getProductGroupProducts",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
                "options": options,
            },
        )

        return result

    async def get_product_groups(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns product groups for a list.

        API operation: feeds.getProductGroups (GET)

        :param list_id: The ID of the list for which to get the product groups
        :returns: array Array with product groups
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "feeds.getProductGroups",
            {
                "list_id": list_id,
            },
        )

        return result

    async def init_feed_refresh(
        self,
        *,
        list_id: int | str,
        feed_id: str,
    ) -> bool:
        """Initiates a refresh process for a feed from a list.

        API operation: feeds.initFeedRefresh (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the feed for which to initiate the refresh process
        :returns: boolean True if the refresh init succeeded, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s
            - 1809: Feed is not active
            - 1810: The refresh process may not be initiated on fixed type feeds
            - 1813: Could not start feed refresh
            - 1814: A refresh process is already running for this feed

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.initFeedRefresh",
            {
                "list_id": list_id,
                "feed_id": feed_id,
            },
        )

        return result

    async def init_product_group_refresh(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
    ) -> bool:
        """Initiates a refresh process for a product group from a list.

        API operation: feeds.initProductGroupRefresh (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param product_group_id: The ID of the product group for which to initiate the refresh
            process
        :returns: boolean True if the refresh init succeeded, False otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1819: The refresh process may not be initiated on user sortby productgroups
            - 1823: No such group with ID: %s
            - 1824: Product group is not active
            - 1825: Could not start product group refresh
            - 1827: A refresh process is already running for this product group

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.initProductGroupRefresh",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
            },
        )

        return result

    async def remove_feed_products(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        product_ids: Sequence[Any] | Mapping[str, Any],
    ) -> int:
        """Removes products from a fixed type feed.

        API operation: feeds.removeFeedProducts (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the fixed type feed from which the products are to be deleted
        :param product_ids: Array containing the ids of the products to be removed from the feed.
        :returns: int The new count of products in the feed
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s
            - 1810: The feed is not of the type fixed
            - 1811: No valid product ids were sent
            - 1812: Please send max 5000 products at once
            - 1815: Could not remove products: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "feeds.removeFeedProducts",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "product_ids": product_ids,
            },
        )

        return result

    async def replace_feed_products(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        product_ids: Sequence[Any] | Mapping[str, Any],
        ignore_missing: int | str,
    ) -> int:
        """Replaces products in a fixed type feed.

        API operation: feeds.replaceFeedProducts (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the fixed type feed in which all the products are to be replaced
        :param product_ids: Array containing the ids of the products which will replace those
            existing in the feed. The products must also exist in a dymamic type feed. Fixed feeds are
            selections of products.
        :param ignore_missing: If you specify ids of products which do not exist in other feeds,
            an error will be returned. Set the value 1 for this parameter to ignore missing products.
        :returns: int The new count of products in the feed
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1808: No such feed with ID: %s
            - 1810: The feed is not of the type fixed
            - 1811: No valid product ids were sent
            - 1812: Please send max 5000 products at once
            - 1815: Could not replace products: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "feeds.replaceFeedProducts",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "product_ids": product_ids,
                "ignore_missing": ignore_missing,
            },
        )

        return result

    async def set_feed_on_list(
        self,
        *,
        list_id: int | str,
        url: str,
        website: str,
        type: str,
        return_id: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> bool | dict[str, Any]:
        """Sets a feed on a list.

        API operation: feeds.setFeedOnList (POST)

        :param list_id: The ID of the list for which to add the feed
        :param url: The URL of the feed, which must be public and outside the NewsMAN domains. For
            the type "fixed", send the name of the feed
        :param website: The website for which the feed is being set. Could also be set to auto for
            the list website.
        :param type: The type of the feed. The value can be one of: "SearchNode",,"Criteo","Google
            Remarketing","Bizoo.ro","Club Afaceri","Facebook","Compari.ro","Price.ro","AdWords
            Remarketing","2Performant","Shopmania.ro","Okazii.ro","Retargeting","Glami","TeamDeals","Google
            Shopping Ads","Summercart","fixed"
        :param return_id: (Opțional) If is true an Array containing the key feed_id (the id of the
            feed) will be returned
        :returns: True when the feed was set; with return_id true, an object with the key feed_id
            (the id of the feed)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1801: Missing feed website, url, or type
            - 1802: Invalid feed type
            - 1803: Invalid feed url
            - 1804: Invalid feed website / Website not allowed for feeds in this list
            - 1806: Could not save feed

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool | dict[str, Any] = await self._caller.call(
            "feeds.setFeedOnList",
            {
                "list_id": list_id,
                "url": url,
                "website": website,
                "type": type,
                "return_id": return_id,
            },
        )

        return result

    async def update_feed(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a feed.

        API operation: feeds.updateFeed (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the feed for which to update the props
        :param props: Hash array with the updated properties. Allowed keys are: - `name` - the
            feed name - `type` - the feed type - `site_url` - The website to which the feed refers -
            `add_products_vat` - Whether to automatically apply VAT to product prices -
            `add_products_vat_percent` - The VAT percent to be applied - `default_currency` - Whether
            to apply a default currency to product prices - `refresh_interval_units` - Number of units
            for the refresh interval (eg: 1) - `refresh_interval_type` - days or hours (eg:
            refresh_interval_units 6 and refresh_interval_type hours will refresh the feed every 6
            hours)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1805: Another feed already exists with this name
            - 1806: Could not update feed
            - 1808: No such feed with ID: %s
            - 1818: %s is not a valid URL / Can not set type %s to this feed / Invalid feed type %s
              / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.updateFeed",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "props": props,
            },
        )

        return result

    async def update_feed_status(
        self,
        *,
        list_id: int | str,
        feed_id: str,
        status: int | str,
    ) -> bool:
        """Updates the status of a feed from a list.

        API operation: feeds.updateFeedStatus (POST)

        :param list_id: The ID of the list to which the feed belongs
        :param feed_id: The ID of the feed for which to update the status
        :param status: The new status of the feed: 0 for inactive, 1 for active
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1806: Could not update feed status
            - 1808: No such feed with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.updateFeedStatus",
            {
                "list_id": list_id,
                "feed_id": feed_id,
                "status": status,
            },
        )

        return result

    async def update_product_group(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a product group.

        API operation: feeds.updateProductGroup (POST)

        :param list_id: The ID of the list to which the product group belongs
        :param product_group_id: The ID of the product group for which to update the props
        :param props: Hash array with the updated properties. Allowed keys are: - `name` - name of
            the group - `feeds_ids` - the ids of the feeds of the group - `sort_by` - The method
            through which the group will sort the products(which products will be displayed first),
            Allowed values are: newest - The newest products from the feeds, random - in a random
            order, top_sell_value - Top sold by value, top_sell_qty - Top sold by quantity,
            top_viewed_site - Top viewed by website, most_viewed_user - Top viewed by a specific user,
            most_purchased_user - Top purchased by a specific user - `filters` - Hash array with
            filters that the product group can apply to products. Allowed keys are: product - filters
            related to the product attributes - hash / array with the following keys allowed: name,
            url, price (array with keys start and stop), categories (array), in_stock (true or false),
            e-commerce - e-commerce related filters - hash / array with the following keys allowed:
            no_purchases (hash / array with keys: start, stop), qty_purchased (hash / array with keys:
            start, stop), value_purchased (hash / array with keys: start / stop), action_date (the
            date that the action refers to - can either be an array with keys start and stop
            (interval) or a string from the following values: today, yesterday, last_7_days,
            current_month, last_month, last_30_days, last_3_months, last_6_months, last_year,
            last_24_months, current_year, previous_year)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1819: Invalid product group sort_by value: %s
            - 1820: Another product group with this name already exists
            - 1821: Could not save product group
            - 1823: No such group with ID: %s
            - 1829: No update properties were sent / Property is not in list of allowed keys: %s
            - 1830: For a user type subfeed, cannot change to a website type subfeed / For a website
              type subfeed, cannot change to a user type subfeed
            - 1831: One of the specified feeds was not found or is not active / One of the specified
              feeds was not found or is not active: %s / Please choose feeds belonging to a single
              website
            - 1833: If specifying a price filter, both (start and stop) values must be sent / If
              specifying a price filter, numeric values must be sent / If using an action_date
              interval, please send both dates / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.updateProductGroup",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
                "props": props,
            },
        )

        return result

    async def update_product_group_status(
        self,
        *,
        list_id: int | str,
        product_group_id: str,
        status: int | str,
    ) -> bool:
        """Updates the status of a product group from a list.

        API operation: feeds.updateProductGroupStatus (POST)

        :param list_id: The ID of the list to which the product group belongs
        :param product_group_id: The ID of the product group for which to update the status
        :param status: The new status of the product group: 0 for inactive, 1 for active
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1821: Could not update product group status
            - 1823: No such group with ID: %s
            - 1831: Group does not have feeds / One of the feeds of the group is no longer active
            - 1832: Cannot activate product group in inactive list

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "feeds.updateProductGroupStatus",
            {
                "list_id": list_id,
                "product_group_id": product_group_id,
                "status": status,
            },
        )

        return result


class AsyncImportApi:
    """The "import" namespace of the NewsMAN API: bulk subscriber imports.

    Reached through ``newsman.import_``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def csvfile(
        self,
        *,
        list_id: int | str,
        segments: Sequence[Any] | None = None,
        csv_data: str,
    ) -> str:
        """Creates a task to import users from csv file (data in $csv_data) into the database.

        Creates a task to import users from csv file (data in $csv_data) into the database. Import
        will run in background. This method was previously published as import.csv; the old name
        remains callable.

        **Rate limit:** 30 calls per hour, counted together with `import.csv`, `import.jsonl`,
        `import.schedulecsv`, `import.schedulecsvfile`, `import.schedulejsonl`.

        API operation: import.csvfile (POST)
        Rate limit: 30 calls per hour, shared with import.csv, import.jsonl, import.schedulecsv, import.schedulecsvfile, import.schedulejsonl.

        :param list_id: The ID of the list for which to import the subscribers
        :param segments: Array of segment ids where the users should be added to. You can also add
            tag names, by using the prefix tag_, to set tags on subscribers, eg: tag_tag1 NewsMAN
            requires it; the SDK sends null when it is left out.
        :param csv_data: The source of the CSV file (comma separated) - Must be UTF-8 encoded -
            CSV data should be delimited by comma only (,) - CSV data can be enclosed in " - first ROW
            of CSV data is the header of the file. Required header is: email. Optional suggeste
            headers: firstname,lastname,ip. Any other header will be used to save the data to the
            subscriber. Saved data can be used when building segments. Recommended: at most 10,000
            rows and 5 MB per call; split larger files into several imports, they finish sooner and
            fail smaller. Hard limits, as the code measures them: 15 million characters (15,728,640,
            about 15 MB of plain text; error 401) and 30,000 lines counted on newlines, header
            included (error 402). Header columns: at most 50 recommended.
        :returns: The ID of the queued import, to pass to import.status. The same list, content
            and segments sent again within 3 hours return the earlier import's ID instead of a new
            import (rarely, while that import is still being registered, the text duplicated).
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot import in
              deactivated list
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 127: Subscriber limit for this account has been reached
            - 144: Cannot import to segment %s / Cannot import to this segment
            - 401: Max size for csv data is 15 MB
            - 402: Max rows for csv exceeded lines %s
            - 403: No headers provided in csv data
            - 404: No email header provided in csv data
            - 405: The only delimiter allowed is comma (,)
            - 408: Import could not be made

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "import.csvfile",
            {
                "list_id": list_id,
                "segments": segments,
                "csv_data": csv_data,
            },
        )

        return result

    async def jsonl(
        self,
        *,
        list_id: int | str,
        segments: Sequence[Any] | None = None,
        json_lines: str,
    ) -> list[Any]:
        """Imports users (specified in the json_lines parameter in JSONL format) immediately.

        Imports users (specified in the json_lines parameter in JSONL format) immediately. A task
        will be created for every 20000 users. You may send a maximum of 100000 lines and 20 MB of
        data per call. The imports will run in the background. This is the JSONL equivalent of
        import.csvfile; use import.schedulejsonl for a scheduled run.

        **Rate limit:** 30 calls per hour, counted together with `import.csv`, `import.csvfile`,
        `import.schedulecsv`, `import.schedulecsvfile`, `import.schedulejsonl`.

        API operation: import.jsonl (POST)
        Rate limit: 30 calls per hour, shared with import.csv, import.csvfile, import.schedulecsv, import.schedulecsvfile, import.schedulejsonl.

        :param list_id: The ID of the list for which to import the subscribers
        :param segments: Array of segment ids where the users should be added to. You can also add
            tag names, by using the prefix tag_, to set tags on subscribers, eg: tag_tag1 NewsMAN
            requires it; the SDK sends null when it is left out.
        :param json_lines: A string containing the users which are to be imported (lines separated
            by newline, each line containing the subscriber information in valid JSON format). Each
            line must contain the email field.
        :returns: The IDs of the queued imports, one per 20,000 accepted lines. A line that is not
            a JSON object, or has no email, is skipped; the list is empty when no line is accepted. A
            batch identical to one sent for the same list and segments within the last 3 hours returns
            the earlier import's ID.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot import in
              deactivated list
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 144: Cannot import to segment %s / Cannot import to this segment
            - 408: Import could not be made
            - 409: Could not parse JSON lines / Max size for json lines is 20 MB / Please send at
              most 100000 lines

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "import.jsonl",
            {
                "list_id": list_id,
                "segments": segments,
                "json_lines": json_lines,
            },
        )

        return result

    async def schedulecsvfile(
        self,
        *,
        list_id: int | str,
        segments: Sequence[Any] | None = None,
        csv_data: str,
        delay: int | str,
    ) -> str:
        """Creates a task to import users from csv file (data in $csv_data) into the database, after
        the specified delay Import will run in background.

        Creates a task to import users from csv file (data in $csv_data) into the database, after
        the specified delay Import will run in background. This method was previously published as
        import.schedulecsv; the old name remains callable.

        **Rate limit:** 30 calls per hour, counted together with `import.csv`, `import.csvfile`,
        `import.jsonl`, `import.schedulecsv`, `import.schedulejsonl`.

        API operation: import.schedulecsvfile (POST)
        Rate limit: 30 calls per hour, shared with import.csv, import.csvfile, import.jsonl, import.schedulecsv, import.schedulejsonl.

        :param list_id: The ID of the list for which to import the subscribers
        :param segments: Array of segment ids where the users should be added to. You can also add
            tag names, by using the prefix tag_, to set tags on subscribers, eg: tag_tag1 NewsMAN
            requires it; the SDK sends null when it is left out.
        :param csv_data: The source of the CSV file (comma separated) - Must be UTF-8 encoded -
            CSV data should be delimited by comma only (,) - CSV data can be enclosed in " - first ROW
            of CSV data is the header of the file. Required header is: email. Optional suggeste
            headers: firstname,lastname,ip. Any other header will be used to save the data to the
            subscriber. Saved data can be used when building segments. Recommended: at most 10,000
            rows and 5 MB per call; split larger files into several imports, they finish sooner and
            fail smaller. Hard limits, as the code measures them: 15 million characters (15,728,640,
            about 15 MB of plain text; error 401) and 30,000 lines counted on newlines, header
            included (error 402). Header columns: at most 50 recommended.
        :param delay: The delay in seconds after which the import will be scheduled
        :returns: The ID of the scheduled import, to pass to import.status. The same list, content
            and segments sent again within 3 hours return the earlier import's ID instead of a new
            import, whatever the delay (rarely, while that import is still being registered, the text
            duplicated).
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot import in
              deactivated list
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 127: Subscriber limit for this account has been reached
            - 144: Cannot import to segment %s / Cannot import to this segment
            - 401: Max size for csv data is 15 MB
            - 402: Max rows for csv exceeded lines %s
            - 403: No headers provided in csv data
            - 404: No email header provided in csv data
            - 405: The only delimiter allowed is comma (,)
            - 408: Import could not be made / Delay is not valid

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str = await self._caller.call(
            "import.schedulecsvfile",
            {
                "list_id": list_id,
                "segments": segments,
                "csv_data": csv_data,
                "delay": delay,
            },
        )

        return result

    async def schedulejsonl(
        self,
        *,
        list_id: int | str,
        segments: Sequence[Any] | None = None,
        json_lines: str,
        delay: int | str,
    ) -> list[Any]:
        """Creates a task to import users (specified in the json_lines parameter in JSONL format).

        Creates a task to import users (specified in the json_lines parameter in JSONL format). A
        task will be created for every 20000 users. You may send a maximum of 100000 lines and 20 MB
        of data per call. The imports will run in the background.

        **Rate limit:** 30 calls per hour, counted together with `import.csv`, `import.csvfile`,
        `import.jsonl`, `import.schedulecsv`, `import.schedulecsvfile`.

        API operation: import.schedulejsonl (POST)
        Rate limit: 30 calls per hour, shared with import.csv, import.csvfile, import.jsonl, import.schedulecsv, import.schedulecsvfile.

        :param list_id: The ID of the list for which to import the subscribers
        :param segments: Array of segment ids where the users should be added to. You can also add
            tag names, by using the prefix tag_, to set tags on subscribers, eg: tag_tag1 NewsMAN
            requires it; the SDK sends null when it is left out.
        :param json_lines: A string containing the users which are to be imported (lines separated
            by newline, each line containing the subscriber information in valid JSON format). Each
            line must contain the email field.
        :param delay: If the imports should start after a period of time, a numerical value
            greater than 0 can be set for delay (the number of seconds after which the imports should
            start)
        :returns: The IDs of the scheduled imports, one per 20,000 accepted lines. A line that is
            not a JSON object, or has no email, is skipped; the list is empty when no line is
            accepted. A batch identical to one sent for the same list and segments within the last 3
            hours returns the earlier import's ID.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot import in
              deactivated list
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 144: Cannot import to segment %s / Cannot import to this segment
            - 408: Import could not be made
            - 409: Could not parse JSON lines / Max size for json lines is 20 MB / Please send at
              most 100000 lines

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "import.schedulejsonl",
            {
                "list_id": list_id,
                "segments": segments,
                "json_lines": json_lines,
                "delay": delay,
            },
        )

        return result

    async def status(
        self,
        *,
        import_id: str,
    ) -> ImportStatus:
        """Retrieves the status of import by ID.

        API operation: import.status (GET)

        :param import_id: The ID of the import for which to get the status
        :returns: The state and the counters of the import
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 406: NO SUCH import found

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: ImportStatus = await self._caller.call(
            "import.status",
            {
                "import_id": import_id,
            },
        )

        return result


class AsyncIntegrationApi:
    """The "integration" namespace of the NewsMAN API: third-party integrations.

    Reached through ``newsman.integration``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def get_integration_mapping(
        self,
        *,
        integration: str,
    ) -> dict[str, Any]:
        """Returns the mapping (allowed settings) for an integration.

        API operation: integration.getIntegrationMapping (GET)

        :param integration: The integration for which to fetch the mapping: `merchantpro`,
            `wordpress`, `magento`, `opencart`, `prestashop`, `cscart`, `pynbooking` or `quicksell`
        :returns: The allowed settings of the integration
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 18001: Integration mapping not found

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "integration.getIntegrationMapping",
            {
                "integration": integration,
            },
        )

        return result

    async def get_list_integration_setup(
        self,
        *,
        list_id: int | str,
        integration: str,
    ) -> Any:
        """Returns a key / value array with the integration settings.

        API operation: integration.getListIntegrationSetup (GET)

        :param list_id: The ID of the list on which the integration was added
        :param integration: The integration for which to fetch the settings: `merchantpro`,
            `wordpress`, `magento`, `opencart`, `prestashop`, `cscart`, `pynbooking` or `quicksell`
        :returns: The saved settings, keyed by setting name; an empty list when nothing is saved.
            The possible keys are the settings that getIntegrationMapping returns for the integration,
            and a setting that was never saved is left out. The values are returned as they were saved
            (an optional setting saved as null is null); older ones may be numbers where text was
            sent. `metadata` comes back as the object that was saved; one saved empty comes back as an
            empty list.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 18001: Invalid integration
            - 18005: Could not fetch integration settings.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Any = await self._caller.call(
            "integration.getListIntegrationSetup",
            {
                "list_id": list_id,
                "integration": integration,
            },
        )

        return result

    async def save_list_integration_setup(
        self,
        *,
        list_id: int | str,
        integration: str,
        payload: str | Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates settings of a list integration.

        API operation: integration.saveListIntegrationSetup (POST)

        :param list_id: The ID of the list on which the integration was added
        :param integration: The name of the integration to update: `merchantpro`, `wordpress`,
            `magento`, `opencart`, `prestashop`, `cscart`, `pynbooking` or `quicksell`
        :param payload: Key / value array with the list integration settings which are to be
            updated. `api_url`, `api_key` and `plugin_version` are required on every call; an optional
            setting that is left out keeps its saved value. Send keys and versions as text, in quotes:
            a long number sent without quotes loses digits. getIntegrationMapping returns the settings
            of each integration. Allowed keys are: - `api_url` - The URL at which NewsMAN can call the
            plugin API. It must be a public https URL, and redirects are not followed. - `api_key` -
            the key required for API access - `plugin_version` - the plugin version (eg: 2.0) -
            `platform_version` - the platform version (eg: 6.9.1) - `platform_server_ip` - the server
            ip - `platform_language` - eg: PHP - `platform_language_version` - eg: 8.0 -
            `platform_has_products` - whether the website has products (only for `wordpress`): 1 or
            any other non-zero number, true, "yes" or "on" for yes; 0, false, "no" or "off" for no. It
            is saved as 1 or 0 - `metadata` - optional, every integration: a JSON object with any data
            the plugin needs to keep, for example `{"endpoints": ["/reservation/list/",
            "/invoice/list/"]}`. Values may be text, numbers, booleans, null, lists and objects, at
            most 5 levels deep and 32 KB as JSON; keys must not be empty, contain a dot or start with
            `$`. Each call that sends it replaces the whole saved object; null clears it. `pynbooking`
            and `quicksell` accept only the three required settings and `metadata`.
        :returns: Always true; a call that fails returns an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 18001: Invalid integration
            - 18002: Unknown integration setting %s
            - 18003: Invalid integration setting value %s for %s
            - 18004: Could not save integration settings
            - 18006: Invalid payload
            - 18007: Missing required setting %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "integration.saveListIntegrationSetup",
            {
                "list_id": list_id,
                "integration": integration,
                "payload": payload,
            },
        )

        return result


class AsyncListApi:
    """The "list" namespace of the NewsMAN API: subscriber lists - creation, properties and
    removal.

    Reached through ``newsman.list``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def all(self) -> list[MailingList]:
        """Returns a hash array with all available lists.

        API operation: list.all (GET)

        :returns: An array of lists. Each list has 3 entries: list_name, list_id and list_type
            (keys)
        :raises ApiError: When NewsMAN refuses the call
        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[MailingList] = await self._caller.call("list.all")

        return result

    async def anonymise_subscriber(
        self,
        *,
        list_id: int | str,
        subscriber_id: int | str,
    ) -> bool:
        """Deletes a subscriber from a list.

        API operation: list.anonymiseSubscriber (POST)

        :param list_id: The ID of the list from which to delete
        :param subscriber_id: The ID of the subscriber
        :returns: boolean True if delete was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.anonymiseSubscriber",
            {
                "list_id": list_id,
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def count(
        self,
        *,
        list_id: int | str,
    ) -> int:
        """Returns the number of active subscribers from a list.

        API operation: list.count (GET)

        :param list_id: The ID of the list for which to get the subscriber count
        :returns: int
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "list.count",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_ips(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns a list with the assigned IPs (one IP address per array item).

        API operation: list.getIps (GET)

        :param list_id: The ID of the list for which to get the ips
        :returns: array List of ips
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / List not found
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.getIps",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_moderators(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns an array with the moderator emails of this list (one email per array item).

        API operation: list.getModerators (GET)

        :param list_id: The ID of the list for which to get the moderators
        :returns: array list of emails
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / List not found
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.getModerators",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_prop(
        self,
        *,
        list_id: int | str,
        prop_name: str,
    ) -> Any:
        """Returns the property specified of a list.

        API operation: list.getProp (GET)

        :param list_id: The ID of the list for which to get the property
        :param prop_name: The property name to get; `branding` returns the list's brand, as
            described for list.getProps
        :returns: The value of the property, as stored (usually a string); for `branding`, a hash
            array with the list's brand
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 105: No such list prop
            - 801: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Any = await self._caller.call(
            "list.getProp",
            {
                "list_id": list_id,
                "prop_name": prop_name,
            },
        )

        return result

    async def get_props(
        self,
        *,
        list_id: int | str,
    ) -> dict[str, Any]:
        """Returns a hash array with the properties of a list.

        API operation: list.getProps (GET)

        :param list_id: The ID of the list for which to get the properties
        :returns: struct
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 801: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "list.getProps",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_subscriber_tags(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns the names of the tags saved for the subscribers of a list.

        Returns the names of the tags saved for the subscribers of a list. It can include tags that
        no subscriber has any more. The names can be sent as they are to `subscriber.addTags` and
        `subscriber.removeTags`, except a name that itself starts with `tag_`, which they refuse.

        API operation: list.getSubscriberTags (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :returns: array List of tag names
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.getSubscriberTags",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_subscriber_variables(
        self,
        *,
        list_id: int | str,
    ) -> list[Any]:
        """Returns the custom variables for the subscribers of a list.

        Returns the custom variables for the subscribers of a list. Tags and the variables NewsMAN
        uses internally are not included; for tags use `list.getSubscriberTags`.

        API operation: list.getSubscriberVariables (GET)

        :param list_id: The ID of the list for which to get the variables
        :returns: array List of variables, each with its name and type
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.getSubscriberVariables",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_subscribers(
        self,
        *,
        list_id: int | str,
        status: str,
        since: str | datetime.date | None = None,
        start_page: int | None = None,
        limit: int | None = None,
    ) -> list[Any]:
        """Returns the subscribers matching status and since (optional) for a list.

        API operation: list.getSubscribers (GET)

        :param list_id: The ID of the list for which to get the subscribers
        :param status: The subscribers to return (case-insensitive): - `subscribed` - subscribed,
            active and not bounced (the default when the value is empty or null) - `unsubscribed` -
            unsubscribed - `bounced` - bounced - `inactivated` - inactive (the response labels them
            `inactive`) Any other value is refused with error 110. Subscribers who reported spam are
            listed by `download.reported_spam`.
        :param since: Date since joining the list (>=), UTC date, format: YYYY-MM-DD HH:mm:ss
            NewsMAN requires it; the SDK sends null when it is left out.
        :param start_page: Optional, for large lists. The page number to start. Defaults to first
            page (page = 0). NewsMAN requires it; the SDK sends null when it is left out.
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000. NewsMAN requires it; the SDK sends null when it is
            left out.
        :returns: array Hash array, each array item has: subscriber_id, email, date (refering to
            status, can be: subscribed, unsubscribed, bounced, spam, inactivated (lowercase)).
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 110: Invalid status: use subscribed, unsubscribed, bounced or inactivated
            - 137: Invalid date/time
            - 801: Database error / Please start from the first page and traverse pages
              consecutively. The first page is 0

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.getSubscribers",
            {
                "list_id": list_id,
                "status": status,
                "since": since,
                "start_page": start_page,
                "limit": limit,
            },
        )

        return result

    async def refresh_subscriber_variables(
        self,
        *,
        list_id: int | str,
    ) -> bool:
        """Refreshes the custom variables for the subscribers of a list.

        API operation: list.refreshSubscriberVariables (POST)

        :param list_id: The ID of the list for which to update the variables
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.refreshSubscriberVariables",
            {
                "list_id": list_id,
            },
        )

        return result

    async def set_moderators(
        self,
        *,
        list_id: int | str,
        moderators: Sequence[Any],
    ) -> bool:
        """Replaces the moderators of a list with new moderators.

        API operation: list.setModerators (POST)

        :param list_id: The ID of the list for which to update the moderators
        :param moderators: Array with one email per array item
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: Moderators must be an array / Moderators must contain at least 1 valid email

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.setModerators",
            {
                "list_id": list_id,
                "moderators": moderators,
            },
        )

        return result

    async def subscribers_evolution(
        self,
        *,
        list_id: int | str,
        start_date: int | str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: int | str | datetime.date | bool | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
        month: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> list[Any]:
        """Returns, for a list, the evolution of the subscribers during a certain period (grouped by
        days: no.

        Returns, for a list, the evolution of the subscribers during a certain period (grouped by
        days: no. total subscribers, no. eligible subscribers, no. unsubscribes, no. spam reports,
        no. hardbounces)

        This method can also deliver its result as a CSV file: request
        `/v2/list/subscribersEvolution.csv` - same parameters, same data, returned as a file
        attachment instead of a JSON body. Errors still return as JSON.

        API operation: list.subscribersEvolution (GET)

        :param list_id: The ID of the list for which to get the evolution of the subscribers
        :param start_date: Optional, the start date of the period for which to fetch results (>=),
            UTC date, format: YYYY-MM-DD
        :param stop_date: Optional, the stop date of the period for which to fetch results (<=),
            UTC date, format: YYYY-MM-DD
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :param month: Optional, the period is defined by the month (eg: 5 or 2025-05). Can be used
            as an alternative for start_date and stop_date
        :returns: An array with one item per day in the period. Each item has: list_id,
            total_subscribers_count, eligible_subscribers_count, date, unsubscribes_count,
            spam_reports_count, hardbounces_count
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 14001: The period interval must be max 90 days
            - 14002: The period interval is invalid
            - 14003: There was an error retrieving the data

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.subscribersEvolution",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "days": days,
                "month": month,
            },
        )

        return result

    async def subscribers_evolution_csv(
        self,
        *,
        list_id: int | str,
        start_date: int | str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: int | str | datetime.date | bool | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
        month: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> str:
        """Returns, for a list, the evolution of the subscribers during a certain period (grouped by
        days: no, as CSV text.

        Returns, for a list, the evolution of the subscribers during a certain period (grouped by
        days: no. total subscribers, no. eligible subscribers, no. unsubscribes, no. spam reports,
        no. hardbounces)

        This method can also deliver its result as a CSV file: request
        `/v2/list/subscribersEvolution.csv` - same parameters, same data, returned as a file
        attachment instead of a JSON body. Errors still return as JSON.

        API operation: list.subscribersEvolution (GET), CSV output

        :param list_id: The ID of the list for which to get the evolution of the subscribers
        :param start_date: Optional, the start date of the period for which to fetch results (>=),
            UTC date, format: YYYY-MM-DD
        :param stop_date: Optional, the stop date of the period for which to fetch results (<=),
            UTC date, format: YYYY-MM-DD
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :param month: Optional, the period is defined by the month (eg: 5 or 2025-05). Can be used
            as an alternative for start_date and stop_date
        :returns: The CSV text
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 14001: The period interval must be max 90 days
            - 14002: The period interval is invalid
            - 14003: There was an error retrieving the data

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        return await self._caller.call_csv(
            "list.subscribersEvolution",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "days": days,
                "month": month,
            },
        )

    async def subscribers_history(
        self,
        *,
        list_id: int | str,
        count: int | str,
        before_timestamp: str,
    ) -> list[Any]:
        """Returns an array with the history entries for the subscribers of a list.

        API operation: list.subscribersHistory (GET)

        :param list_id: The ID of the list for which to get the history
        :param count: Number of entries to return, a whole number from 1 to 5000. Any other value
            is refused (error 12).
        :param before_timestamp: Cursor for paging, newest first. Pass the `history_id`
            (recommended) or the `timestamp` of the last entry received; only older entries are
            returned. Only the `history_id` pages exactly: with a `timestamp`, entries written up to
            about 0.1 ms before it may be skipped. A timestamp is seconds with an optional fraction
            (`1503058928`, `1503058928.0391`). Empty, null or 0: start from the newest entry. Any
            other value is refused (error 12).
        :returns: array Hash array, each history item contains the following fields: subscriber_id
            - the subscriber id, email - the subscriber email, newsletter_id - the id the newsletter
            on which the action was made, url - the URL of the link on which the action was made,
            newsletter_subject - the subject the newsletter on which the action was made, date - the
            date of the action (YYYY-mm-dd HH:ii:ss), action - the type of the action (send, view,
            click, bounce, spam, unsubscribe), timestamp - the date of the action as a Unix timestamp
            with a fraction, history_id - the id of the history entry; both can be used for pagination
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: Count must be between 1 and 5000 / Invalid before_timestamp: use seconds with an
              optional fraction, or a history_id

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "list.subscribersHistory",
            {
                "list_id": list_id,
                "count": count,
                "before_timestamp": before_timestamp,
            },
        )

        return result

    async def update_name(
        self,
        *,
        list_id: int | str,
        list_name: str,
    ) -> bool:
        """Updates a list name.

        API operation: list.updateName (POST)

        :param list_id: The ID of the list for which to update the name
        :param list_name: The new name of the list
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 142: List name cannot be empty
            - 143: There is already another list with this name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.updateName",
            {
                "list_id": list_id,
                "list_name": list_name,
            },
        )

        return result

    async def update_prop(
        self,
        *,
        list_id: int | str,
        prop_name: str,
        prop_value: str,
    ) -> bool:
        """Updates one property of a list.

        API operation: list.updateProp (POST)

        :param list_id: The ID of the list for which to update the property
        :param prop_name: The property name to be updated. Can be any of: from_email, from_name,
            replyto_email, replyto_name, link_params_append, send_rate_text, after_unsubscribe_goto
        :param prop_value: The new value of the updated property
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 105: No such list prop
            - 107: Prop not allowed to update
            - 1317: Prop from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.updateProp",
            {
                "list_id": list_id,
                "prop_name": prop_name,
                "prop_value": prop_value,
            },
        )

        return result

    async def update_props(
        self,
        *,
        list_id: int | str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a list.

        API operation: list.updateProps (POST)

        :param list_id: The ID of the list for which to update the properties
        :param props: Hash array with the updated properties of a list. Allowed keys are:
            from_email, from_name, replyto_email, replyto_name, link_params_append, send_rate_text,
            after_unsubscribe_goto. Other keys are skipped; a call with none of the allowed keys is
            refused
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 105: Missing props
            - 107: No prop allowed to update was sent / Prop %s may not be empty
            - 1317: Prop from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "list.updateProps",
            {
                "list_id": list_id,
                "props": props,
            },
        )

        return result

    async def userlistinfo(self) -> dict[str, Any]:
        """Returns a hash array with all available lists.

        API operation: list.userlistinfo (GET)

        :returns: The account's details and its lists. Each list has 4 entries: list_id,
            list_name, site_url and list_type (keys)
        :raises ApiError: When NewsMAN refuses the call
        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call("list.userlistinfo")

        return result


class AsyncNewsletterApi:
    """The "newsletter" namespace of the NewsMAN API: campaigns and their delivery statistics.

    Reached through ``newsman.newsletter``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def all(
        self,
        *,
        list_id: int | str,
        start_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        status: int | str | bool | NotGiven = NOT_GIVEN,
        start: int | str | NotGiven = NOT_GIVEN,
        limit: int | str | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> list[Newsletter]:
        """Returns a list of newsletters with status $status between $start_date, $stop_date
        (inclusive).

        Returns a list of newsletters with status $status between $start_date, $stop_date
        (inclusive). The method can also return results in CSV format by using the CSV output
        format: newsletter.all.csv

        This method can also deliver its result as a CSV file: request `/v2/newsletter/all.csv` -
        same parameters, same data, returned as a file attachment instead of a JSON body. Errors
        still return as JSON.

        API operation: newsletter.all (GET)

        :param list_id: The ID of the list for which to get the newsletters
        :param start_date: Start of the period between which the newsletter was created
        :param stop_date: End of the period between which the newsletter was created
        :param status: Status of newsletter, as a number or a word (case-insensitive): - `all` or
            `any` - all newsletters (also when empty, null or false) - `-1` or `cancelled` - `0` or
            `unconfirmed` (new) - `1` or `confirmed` (also when true) - `2` or `sending` - `3` or
            `paused` - `4` or `resumed` (resumed sending) - `5` or `sent` (finished) - a comma
            separated combination of the above, eg: `1,5` or `confirmed,sent` Any other value is
            refused with error 1318.
        :param start: Optional, for large lists. The page number to start. Defaults to first page
            (page = 0).
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000.
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :returns: Array with newsletters. Each array item is an hash with keys: newsletter_id,
            subject, segments, skip_segments, status, create_date, send_date, stats, view_online_link,
            visual_report_link, preview.
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1318: Invalid status: use -1 to 5 or cancelled, unconfirmed, confirmed, sending,
              paused, resumed, sent, comma separated, or all

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Newsletter] = await self._caller.call(
            "newsletter.all",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "status": status,
                "start": start,
                "limit": limit,
                "days": days,
            },
        )

        return result

    async def all_csv(
        self,
        *,
        list_id: int | str,
        start_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        stop_date: str | datetime.date | bool | NotGiven = NOT_GIVEN,
        status: int | str | bool | NotGiven = NOT_GIVEN,
        start: int | str | NotGiven = NOT_GIVEN,
        limit: int | str | NotGiven = NOT_GIVEN,
        days: int | str | bool | NotGiven = NOT_GIVEN,
    ) -> str:
        """Returns a list of newsletters with status $status between $start_date, $stop_date
        (inclusive), as CSV text.

        Returns a list of newsletters with status $status between $start_date, $stop_date
        (inclusive). The method can also return results in CSV format by using the CSV output
        format: newsletter.all.csv

        This method can also deliver its result as a CSV file: request `/v2/newsletter/all.csv` -
        same parameters, same data, returned as a file attachment instead of a JSON body. Errors
        still return as JSON.

        API operation: newsletter.all (GET), CSV output

        :param list_id: The ID of the list for which to get the newsletters
        :param start_date: Start of the period between which the newsletter was created
        :param stop_date: End of the period between which the newsletter was created
        :param status: Status of newsletter, as a number or a word (case-insensitive): - `all` or
            `any` - all newsletters (also when empty, null or false) - `-1` or `cancelled` - `0` or
            `unconfirmed` (new) - `1` or `confirmed` (also when true) - `2` or `sending` - `3` or
            `paused` - `4` or `resumed` (resumed sending) - `5` or `sent` (finished) - a comma
            separated combination of the above, eg: `1,5` or `confirmed,sent` Any other value is
            refused with error 1318.
        :param start: Optional, for large lists. The page number to start. Defaults to first page
            (page = 0).
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000.
        :param days: Optional, searches for the last days specified by the value (eg: 90). Can be
            used as an alternative for start_date and stop_date.
        :returns: The CSV text
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1318: Invalid status: use -1 to 5 or cancelled, unconfirmed, confirmed, sending,
              paused, resumed, sent, comma separated, or all

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        return await self._caller.call_csv(
            "newsletter.all",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "status": status,
                "start": start,
                "limit": limit,
                "days": days,
            },
        )

    async def cancel(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Cancels a newsletter.

        API operation: newsletter.cancel (POST)

        :param newsletter_id: The ID of the newsletter to be cancelled
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Newsletter %s can't cancel

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.cancel",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def confirm(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Confirms a newsletter via API.

        API operation: newsletter.confirm (POST)

        :param newsletter_id: The ID of the newsletter to be confirmed
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 108: Cannot confirm newsletter on deactivated list
            - 1312: Newsletter %s can't confirm
            - 1316: Newsletter confirmation not allowed for this account - account locked /
              Newsletter confirmation not allowed for this account - maximum free credits limit has
              been reached / Newsletter confirmation not allowed for this account - not enough SMS
              credits / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.confirm",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def create(
        self,
        *,
        list_id: int | str,
        html: str | bool,
        text: str | bool,
        newsletter_props: Sequence[Any] | Mapping[str, Any],
    ) -> int | str:
        """Creates a new newsletter in this list.

        API operation: newsletter.create (POST)

        :param list_id: The list_id in which the newsletter is created
        :param html: The html content or false if no html present
        :param text: The text alternative or false if no text present
        :param newsletter_props: Hash array with newsletter props. Allowed keys are: - `subject` -
            the newsletter subject. will be encoded using encoding. required - `encoding` - the
            default encoding of this newsletter (default utf-8). optional - `txt_encoding` - the
            encoding of the text part (default: encoding). optional - `html_encoding` - the encoding
            of the html part (default: encoding). optional - `use_best_time` - Send to each subscriber
            at the time they are most active (default false). optional - `resend_unopen_id` - Send to
            those which have received the newsletter with this id and did not open it. optional -
            `preheader` - the preview text shown after the subject in the inbox. optional -
            `from_email`, `from_name` - the sender (default: the list sender); the from email must be
            on a validated domain. optional - `replyto_email`, `replyto_name` - the reply-to address
            and name. optional - `campaign_name` - the campaign name shown in the reports. optional -
            `link_params_append` - the parameters appended to the tracked links (default: the list
            setting). optional Any other key is ignored.
        :returns: string|int the newsletter id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot create
              newsletter on deactivated list
            - 201: Internal ERROR. / Internal Database Error.
            - 132: Campaign content validation errors: %s / Campaign content validation errors: %s
              product groups are missing. Are you importing content from another list ? There should
              be product groups with the same name in this list / Missing both html and txt content.
            - 133: Missing subject param. / Subject length cannot exceed 500 characters.
            - 1311: Invalid resend to unopen newsletter id.
            - 1317: List from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "newsletter.create",
            {
                "list_id": list_id,
                "html": html,
                "text": text,
                "newsletter_props": newsletter_props,
            },
        )

        return result

    async def get_excluded_segments(
        self,
        *,
        newsletter_id: int | str,
    ) -> list[Any]:
        """Returns a hash array with the excluded segments of a newsletter.

        API operation: newsletter.getExcludedSegments (GET)

        :param newsletter_id: The ID of the newsletter for which to get the excluded segments
        :returns: array containing the excluded segments ids
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "newsletter.getExcludedSegments",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def get_prop(
        self,
        *,
        newsletter_id: int | str,
        prop_name: str,
    ) -> Any:
        """Returns the specified property of a newsletter.

        API operation: newsletter.getProp (GET)

        :param newsletter_id: The ID of the newsletter for which to get the property
        :param prop_name: The property name. Allowed is any of: - `from_email` - From Email, ex:
            newsletter@newsmanapp.com - `from_name` - From Name, ex: Newsman Newsletter -
            `replyto_email` - Reply To Email - `replyto_name` - Reply To Name - `campaign_name` - The
            campaign name (showed in the reports)
        :returns: The value of the property, as stored (usually a string)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such newsletter with ID: %s
            - 1311: No such prop: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Any = await self._caller.call(
            "newsletter.getProp",
            {
                "newsletter_id": newsletter_id,
                "prop_name": prop_name,
            },
        )

        return result

    async def get_props(
        self,
        *,
        newsletter_id: int | str,
    ) -> dict[str, Any]:
        """Returns a hash array with the properties of a newsletter.

        API operation: newsletter.getProps (GET)

        :param newsletter_id: The ID of the newsletter for which to get the properties
        :returns: struct key = value array
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such newsletter with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "newsletter.getProps",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def get_segments(
        self,
        *,
        newsletter_id: int | str,
    ) -> list[Any]:
        """Returns a hash array with the segments of a newsletter.

        API operation: newsletter.getSegments (GET)

        :param newsletter_id: The ID of the newsletter for which to get the segments
        :returns: array containing the segments ids
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "newsletter.getSegments",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def links_clicked(
        self,
        *,
        newsletter_id: int | str,
    ) -> list[Any]:
        """Returns links clicked for the specified newsletter.

        API operation: newsletter.linksClicked (GET)

        :param newsletter_id: The ID of the newsletter for which to get the clicked links
        :returns: array Array with stats (link, number of clicks, last click time)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 18: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "newsletter.linksClicked",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def pause(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Pauses a sending newsletter.

        API operation: newsletter.pause (POST)

        :param newsletter_id: The ID of the newsletter to be paused
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Newsletter %s can't pause

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.pause",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def restart(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Restarts a cancelled / sent newsletter.

        API operation: newsletter.restart (POST)

        :param newsletter_id: The ID of the newsletter to be restarted
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 1312: Newsletter %s can't restart. Only sent newsletters may be restarted

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.restart",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def resume(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Resumes a paused newsletter.

        API operation: newsletter.resume (POST)

        :param newsletter_id: The ID of the newsletter to be resumed
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Newsletter %s can't resume

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.resume",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def schedule(
        self,
        *,
        newsletter_id: int | str,
        schedule_time: str,
    ) -> bool:
        """Schedules a newsletter to be sent in the future.

        API operation: newsletter.schedule (POST)

        :param newsletter_id: The ID of the newsletter for which to set the schedule
        :param schedule_time: The schedule UNIVERSAL Time (UTC / GMT+0), format: YYYY-MM-DD
            HH:II:SS
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 136: Invalid schedule date/time
            - 137: Invalid schedule date/time
            - 138: Invalid schedule date/time
            - 1312: Newsletter %s can't schedule

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.schedule",
            {
                "newsletter_id": newsletter_id,
                "schedule_time": schedule_time,
            },
        )

        return result

    async def send_confirm(
        self,
        *,
        newsletter_id: int | str,
    ) -> bool:
        """Sends a newsletter confirmation mail.

        API operation: newsletter.sendConfirm (POST)

        :param newsletter_id: The ID of the newsletter for which to send the confirmation
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 1312: Newsletter %s can't confirm

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.sendConfirm",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def send_test(
        self,
        *,
        list_id: int | str,
        html: str,
        text: str,
        emails: Sequence[Any] | Mapping[str, Any],
        subject: str,
    ) -> bool:
        """Sends a test to the specified emails.

        API operation: newsletter.sendTest (POST)

        :param list_id: The list_id for which the test is made
        :param html: The html content
        :param text: The text alternative
        :param emails: Array with emails (recipients of the test)
        :param subject: The subject for the test
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1315: A maximum of 5 emails is allowed / An email is not valid / Either html or text
              must not be empty / ...
            - 1317: List from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.sendTest",
            {
                "list_id": list_id,
                "html": html,
                "text": text,
                "emails": emails,
                "subject": subject,
            },
        )

        return result

    async def set_alternate_content(
        self,
        *,
        newsletter_id: int | str,
        akey: str,
        content: str,
    ) -> bool:
        """Sets the alternate content for a newsletter (viewable online at
        ##NEWSMAN:view_online##?akey=<akey>).

        Sets the alternate content for a newsletter (viewable online at
        ##NEWSMAN:view_online##?akey=<akey>). Only an unconfirmed newsletter can have its alternate
        content set

        API operation: newsletter.setAlternateContent (POST)

        :param newsletter_id: The ID of the newsletter for which to update the segments
        :param akey: The alternate key
        :param content: The html content
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 139: No content for newsletter ID: %s.
            - 1312: Newsletter %s can't set content
            - 1314: The newsletter is not unconfirmed.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.setAlternateContent",
            {
                "newsletter_id": newsletter_id,
                "akey": akey,
                "content": content,
            },
        )

        return result

    async def set_excluded_segments(
        self,
        *,
        newsletter_id: int | str,
        segment_ids: Sequence[Any],
    ) -> bool:
        """Updates the excluded segments of a newsletter.

        Updates the excluded segments of a newsletter. Only an unconfirmed newsletter can have its
        segments changed

        API operation: newsletter.setExcludedSegments (POST)

        :param newsletter_id: The ID of the newsletter for which to update the excluded segments
        :param segment_ids: Array of excluded segment ids (one int per array item)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Newsletter %s can't set segments
            - 1314: The newsletter is not unconfirmed.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.setExcludedSegments",
            {
                "newsletter_id": newsletter_id,
                "segment_ids": segment_ids,
            },
        )

        return result

    async def set_segments(
        self,
        *,
        newsletter_id: int | str,
        segment_ids: Sequence[Any],
    ) -> bool:
        """Updates the segments of a newsletter.

        Updates the segments of a newsletter. Only an unconfirmed newsletter can have its segments
        changed

        API operation: newsletter.setSegments (POST)

        :param newsletter_id: The ID of the newsletter for which to update the segments
        :param segment_ids: Array of segment ids (one int per array item)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Newsletter %s can't set segments
            - 1314: The newsletter is not unconfirmed.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.setSegments",
            {
                "newsletter_id": newsletter_id,
                "segment_ids": segment_ids,
            },
        )

        return result

    async def stats(
        self,
        *,
        newsletter_id: int | str,
    ) -> dict[str, Any]:
        """Returns stats for the specified newsletter.

        API operation: newsletter.stats (GET)

        :param newsletter_id: The ID of the newsletter for which to get the stats
        :returns: struct Array with stats (send count, send speed, views, clicks, unsubscribes,
            bounces, spam reports, report links)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such newsletter with ID: %s
            - 18: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "newsletter.stats",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def statusactions(
        self,
        *,
        newsletter_id: int | str,
    ) -> dict[str, Any]:
        """Returns info about the newsletter status and actions which may be taken.

        API operation: newsletter.statusactions (GET)

        :param newsletter_id: The ID of the newsletter for which to get the status
        :returns: The newsletter's status and the actions available for it
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "newsletter.statusactions",
            {
                "newsletter_id": newsletter_id,
            },
        )

        return result

    async def subscribers_history(
        self,
        *,
        newsletter_id: int | str,
        count: int | str,
        before_timestamp: str,
    ) -> list[Any]:
        """Returns an array with the history entries for the subscribers of a newsletter.

        API operation: newsletter.subscribersHistory (GET)

        :param newsletter_id: The ID of the newsletter for which to get the history
        :param count: Number of entries to return, a whole number from 1 to 5000. Any other value
            is refused (error 12).
        :param before_timestamp: Cursor for paging, newest first. Pass the `history_id`
            (recommended) or the `timestamp` of the last entry received; only older entries are
            returned. Only the `history_id` pages exactly: with a `timestamp`, entries written up to
            about 0.1 ms before it may be skipped. A timestamp is seconds with an optional fraction
            (`1503058928`, `1503058928.0391`). Empty, null or 0: start from the newest entry. Any
            other value is refused (error 12).
        :returns: array Hash array, each history item contains the following fields: subscriber_id
            - the subscriber id, email - the subscriber email, newsletter_id - the id the newsletter
            on which the action was made, url - the URL of the link on which the action was made,
            newsletter_subject - the subject the newsletter on which the action was made, date - the
            date of the action (YYYY-mm-dd HH:ii:ss), action - the type of the action (send, view,
            click, bounce, spam, unsubscribe), timestamp - the date of the action as a Unix timestamp
            with a fraction, history_id - the id of the history entry; both can be used for pagination
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such newsletter with ID: %s
            - 12: Count must be between 1 and 5000 / Invalid before_timestamp: use seconds with an
              optional fraction, or a history_id

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "newsletter.subscribersHistory",
            {
                "newsletter_id": newsletter_id,
                "count": count,
                "before_timestamp": before_timestamp,
            },
        )

        return result

    async def update_prop(
        self,
        *,
        newsletter_id: int | str,
        prop_name: str,
        prop_value: str,
    ) -> bool:
        """Updates one property of a newsletter.

        API operation: newsletter.updateProp (POST)

        :param newsletter_id: The ID of the newsletter for which to update the property
        :param prop_name: The property name to be updated. Can be any of: - `from_email` - From
            Email, ex: newsletter@newsmanapp.com - `from_name` - From Name, ex: Newsman Newsletter -
            `replyto_email` - Reply To Email - `replyto_name` - Reply To Name - `campaign_name` - The
            campaign name (showed in the reports)
        :param prop_value: The new value of the updated property
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 206: Prop %s must be a non-empty string / Prop %s must be a valid email address / Prop
              campaign_name must be a string / ...
            - 1317: Prop from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.updateProp",
            {
                "newsletter_id": newsletter_id,
                "prop_name": prop_name,
                "prop_value": prop_value,
            },
        )

        return result

    async def update_props(
        self,
        *,
        newsletter_id: int | str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a newsletter.

        API operation: newsletter.updateProps (POST)

        :param newsletter_id: The ID of the newsletter for which to update the properties
        :param props: Hash array with the updated properties of a list. Allowed keys are: -
            `from_email` - From Email, ex: newsletter@newsmanapp.com - `from_name` - From Name, ex:
            Newsman Newsletter - `replyto_email` - Reply To Email - `replyto_name` - Reply To Name -
            `campaign_name` - The campaign name (showed in the reports)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 206: Prop %s must be a non-empty string / Prop %s must be a valid email address / Prop
              campaign_name must be a string / ...
            - 1317: Prop from email is not validated

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "newsletter.updateProps",
            {
                "newsletter_id": newsletter_id,
                "props": props,
            },
        )

        return result


class AsyncRemarketingApi:
    """The "remarketing" namespace of the NewsMAN API: remarketing sites, events and orders.

    Reached through ``newsman.remarketing``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def clear_cart(
        self,
        *,
        email: str,
        list_id: int | str,
    ) -> bool:
        """Clears the cart for the list that is linked to the website and the user with the email
        address.

        Clears the cart for the list that is linked to the website and the user with the email
        address. Returns false on any failure, including a list_id the account cannot access; no
        error is raised

        **Rate limit:** calls to this method are not counted against any limit.

        API operation: remarketing.clearCart (POST)
        Rate limit: not counted against the account limit.

        :param email: The email address of the user for which is
        :param list_id: The ID of the list linked to the website for which to clear the shopping
            cart
        :returns: True when the cart was cleared; false when the list is not accessible to this
            API key or the clearing failed (no error is returned)
        :raises ApiError: When NewsMAN refuses the call
        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "remarketing.clearCart",
            {
                "email": email,
                "list_id": list_id,
            },
        )

        return result

    async def get_settings(
        self,
        *,
        list_id: int | str,
    ) -> dict[str, Any]:
        """Returns a hash array with the remarketing properties of a list.

        Returns a hash array with the remarketing properties of a list

        **Rate limit:** calls to this method are not counted against any limit.

        API operation: remarketing.getSettings (GET)
        Rate limit: not counted against the account limit.

        :param list_id: The ID of the list for which to get the remarketing properties
        :returns: The remarketing settings and the integration code of the list
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1701: List deleted
            - 1702: Could not fetch remarketing code

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "remarketing.getSettings",
            {
                "list_id": list_id,
            },
        )

        return result

    async def save_order(
        self,
        *,
        list_id: int | str,
        order_details: Sequence[Any] | Mapping[str, Any],
        order_products: Sequence[Any] | Mapping[str, Any],
    ) -> str | bool:
        """Saves an order for the list that is linked to the website.

        Saves an order for the list that is linked to the website

        **Rate limit:** calls to this method are not counted against any limit.

        API operation: remarketing.saveOrder (POST)
        Rate limit: not counted against the account limit.

        :param list_id: The ID of the list linked to the website for which to save the order
        :param order_details: Hash array with order details. Allowed keys are: - `order_no` - the
            order id from the website. required - `lastname` - the buyer's last name. required -
            `firstname` - the buyer's first name. required - `email` - the buyer's email address.
            required - `phone` - the buyer's phone number. required - `status` - the status of the
            order. optional - `created_at` - the date at which the order was created (YYYY-mm-dd
            HH:ii:ss). optional - `discount_code` - the discount code used when placing the order, if
            any. optional - `discount` - the amount / value by which the total amount was reduced, if
            any. optional - `shipping` - value / amount paid for the shipping (shipping fee). If there
            is no shipping charge, send value 0. required - `rebates` - value/amount paid for the
            rebates. optional - `fees` - value/amount paid for the fees. If there is no fees charge,
            send value 0. required - `total` - amount / total amount of payment for the order sent.
            Note that this the total amount the buyer actually pays, the amount obtained after
            applying any discount and/or shipping fee. required - `currency` - the currency in which
            the sales prices of products are denominated. required
        :param order_products: Indexed array with associative arrays containing ordered products'
            details. Allowed keys are: - `id` - the product id from the website. required - `quantity`
            - the quantity ordered for the product. required - `price` - the sale price of the
            product. required - `variation_code` - variation code of the ordered product. If the
            product does not have variation will send a empty string (no character string "").
            required
        :returns: The NewsMAN id of the saved purchase, or of the existing order when it was saved
            before; "already_saved" when the same order was received in the last hour; false when the
            purchase could not be queued
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1503: Invalid order details email / Missing order details param %s / Missing order
              details param list_id
            - 1504: Missing order product param %s for product number [%s]
            - 1506: Could not save order: %s
            - 1508: List does not have remarketing enabled

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: str | bool = await self._caller.call(
            "remarketing.saveOrder",
            {
                "list_id": list_id,
                "order_details": order_details,
                "order_products": order_products,
            },
        )

        return result

    async def save_orders(
        self,
        *,
        list_id: int | str,
        orders: Sequence[Any],
    ) -> dict[str, Any]:
        """Schedules the saving of multiple orders (up to 5000) for the list that are linked to the
        website.

        Schedules the saving of multiple orders (up to 5000) for the list that are linked to the
        website. Only purchases with validated data will be saved. Saving the purchases will be done
        in the background.

        **Rate limit:** 30 calls per minute, counted together with `remarketing.saveOrdersFromXML`.

        API operation: remarketing.saveOrders (POST)
        Rate limit: 30 calls per minute, shared with remarketing.saveOrdersFromXML.

        :param list_id: The ID of the list linked to the website for which to save the orders
        :param orders: Array containing the orders. Each element should be an array containing the
            order data. Allowed keys are: - `order_no` - the order id from the website, a text or a
            whole number above 0; 0, "0", negative or fractional numbers, true and false are not
            accepted. required - `lastname` - the buyer's last name. required - `firstname` - the
            buyer's first name. required - `email` - the buyer's email address. required - `phone` -
            the buyer's phone number. required - `status` - the status of the order. optional -
            `created_at` - the date at which the order was created (YYYY-mm-dd HH:ii:ss). optional -
            `discount_code` - the discount code used when placing the order, if any. optional -
            `discount` - the amount / value by which the total amount was reduced, if any. optional -
            `shipping` - value / amount paid for the shipping (shipping fee). If there is no shipping
            charge, send value 0. required - `rebates` - value/amount paid for the rebates. optional -
            `fees` - value/amount paid for the fees. If there is no fees charge, send value 0.
            required - `total` - amount / total amount of payment for the order sent. Note that this
            the total amount the buyer actually pays, the amount obtained after applying any discount
            and/or shipping fee. required - `currency` - the currency in which the sales prices of
            products are denominated. required - `products` - Array containing the products of the
            order. Each element should be an associative array with product props. Allowed keys for
            each product are: - `id` - the product id from the website. required - `quantity` - the
            quantity ordered for the product. required - `price` - the sale price of the product.
            required - `variation_code` - variation code of the ordered product. If the product does
            not have variation will send a empty string (no character string ""). required
        :returns: One result per order, keyed by order_no. An invalid order without an order_no,
            or with an order_no that is not accepted (0, "0", a negative or fractional number, true or
            false), is left out
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1507: No valid purchases sent
            - 1508: List does not have remarketing enabled
            - 1509: Please send a maximum of 5000 purchases at a time

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "remarketing.saveOrders",
            {
                "list_id": list_id,
                "orders": orders,
            },
        )

        return result

    async def save_orders_from_xml(
        self,
        *,
        list_id: int | str,
        orders_xml: str,
    ) -> dict[str, Any]:
        """Schedules the saving, from the XML-formatted string, of multiple orders (up to 5000) for the
        list that are linked to the website.

        Schedules the saving, from the XML-formatted string, of multiple orders (up to 5000) for the
        list that are linked to the website. Only purchases with validated data will be saved.
        Saving the purchases will be done in the background.

        **Rate limit:** 30 calls per minute, counted together with `remarketing.saveOrders`.

        API operation: remarketing.saveOrdersFromXML (POST)
        Rate limit: 30 calls per minute, shared with remarketing.saveOrders.

        :param list_id: The ID of the list linked to the website for which to save the orders
        :param orders_xml: An XML-formatted string containing one or more customer orders to be
            imported in bulk. The XML must contain a single root element `<orders>`, and each
            individual `<order>` element must be a direct child of `<orders>`. Allowed nodes for each
            `<order>` are: - `order_no` or `id_order` - the order id from the website; 0 is not
            accepted. required - `date_add` or `created_at` - the date the order was placed in
            YYYY-MM-DD HH:MM:SS format. optional - `lastname` - the buyer's last name. required -
            `firstname` - the buyer's first name. required - `email` - the buyer's email address.
            required - `phone` - the buyer's phone number. required - `status` - the status of the
            order. optional - `discount_code` - the discount code used when placing the order, if any.
            optional - `discount` - the amount / value by which the total amount was reduced, if any.
            optional - `shipping` - value / amount paid for the shipping (shipping fee). If there is
            no shipping charge, send value 0. required - `rebates` - value/amount paid for the
            rebates. optional - `fees` - value/amount paid for the fees. If there is no fees charge,
            send value 0. required - `total` or `total_paid` - amount / total amount of payment for
            the order sent. Note that this the total amount the buyer actually pays, the amount
            obtained after applying any discount and/or shipping fee. required - `currency` - the
            currency in which the sales prices of products are denominated. required - `products` -
            All products should be under a `<product>` child node of `<products>`. Allowed nodes for
            each product are: - `id` - the product id from the website. required - `quantity` - the
            quantity ordered for the product. required - `price` - the sale price of the product.
            required - `variation_code` - variation code of the ordered product. If the product does
            not have variation will send a empty string (no character string ""). required
        :returns: One result per order, keyed by its order number (order_no or id_order). An
            invalid order without an order number, or with order number 0, is left out
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1507: No valid purchases sent
            - 1508: List does not have remarketing enabled
            - 1509: Please send a maximum of 5000 purchases at a time

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "remarketing.saveOrdersFromXML",
            {
                "list_id": list_id,
                "orders_xml": orders_xml,
            },
        )

        return result

    async def set_purchase_status(
        self,
        *,
        list_id: int | str,
        order_id: str,
        status: str,
        email: str | NotGiven = NOT_GIVEN,
    ) -> bool:
        """Saves a new status for one order, from a list of predefined statuses.

        Saves a new status for one order, from a list of predefined statuses

        **Rate limit:** calls to this method are not counted against any limit.

        API operation: remarketing.setPurchaseStatus (POST)
        Rate limit: not counted against the account limit.

        :param list_id: The ID of the list that is linked to the website
        :param order_id: The ID of the order from the website
        :param status: The new status of the order from the website. Status is platform dependent:
            - Wordpress: pending, processing, on-hold, completed, canceled, refunded, failed -
            Magento: processing, fraud, pending_payment, payment_review, pending, holded, STATE_OPEN,
            complete, closed, canceled - Prestashop: cheque, payment, preparation, shipped,
            order_canceled, refund, payment_error
        :param email: Specify an email if you wish to clear the cart of the customer associated
            with the purchase (optional)
        :returns: Always true; a failure is returned as an error. When the order is not found yet,
            setting its status is retried in the background
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1502: Empty status not allowed for purchase.
            - 1505: No site_id for list_id: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "remarketing.setPurchaseStatus",
            {
                "list_id": list_id,
                "order_id": order_id,
                "status": status,
                "email": email,
            },
        )

        return result


class AsyncSegmentApi:
    """The "segment" namespace of the NewsMAN API: subscriber segments within a list.

    Reached through ``newsman.segment``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def add_subscriber(
        self,
        *,
        segment_id: int | str,
        subscriber_id: int | str,
    ) -> bool:
        """Adds a subscriber to the segment.

        API operation: segment.addSubscriber (POST)

        :param segment_id: The ID of the segment for which to add the subscriber
        :param subscriber_id: The ID of the subscriber to be added
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 144: Cannot add subscriber to this segment / Subscriber and segment do not match

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.addSubscriber",
            {
                "segment_id": segment_id,
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def all(
        self,
        *,
        list_id: int | str,
    ) -> list[Segment]:
        """Returns a hash array with all available segments for a list.

        Returns a hash array with all available segments for a list

        **Rate limit:** 20 calls per minute.

        API operation: segment.all (GET)
        Rate limit: 20 calls per minute.

        :param list_id: The ID of the list for which to get the segments; a comma-separated list
            of IDs, or all for every list this API key may access
        :returns: The segments of the list, or of every list list_id names, newest first
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / List not found
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Segment] = await self._caller.call(
            "segment.all",
            {
                "list_id": list_id,
            },
        )

        return result

    async def clear(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Removes all subscribers from this segment.

        API operation: segment.clear (POST)

        :param segment_id: The ID of the segment from which to remove the subscribers
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 144: Cannot clear this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.clear",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def count(
        self,
        *,
        segment_id: int | str,
    ) -> int:
        """Returns the number of active subscribers from a segment.

        API operation: segment.count (GET)

        :param segment_id: The ID of the list for which to get the subscriber count
        :returns: The number of active subscribers in the segment, as last counted; 0 when it has
            not been counted
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "segment.count",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def create(
        self,
        *,
        list_id: int | str,
        segment_name: str,
    ) -> int:
        """Creates a new segment for a list.

        API operation: segment.create (POST)

        :param list_id: The ID of the list in which to create the segment
        :param segment_name: The name of the segment
        :returns: The ID of the new segment
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 142: Segment name cannot be empty
            - 143: There is already another segment with this name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "segment.create",
            {
                "list_id": list_id,
                "segment_name": segment_name,
            },
        )

        return result

    async def delete(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Removes a segment from the database.

        API operation: segment.delete (POST)

        :param segment_id: The ID of the segment to be deleted
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 144: Cannot delete this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.delete",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def get_subscribers(
        self,
        *,
        segment_id: int | str,
        start: int | None = None,
        limit: int | None = None,
    ) -> list[Any]:
        """Returns the subscribers for a segment.

        API operation: segment.getSubscribers (GET)

        :param segment_id: The ID of the segment for which to get the subscribers
        :param start: Optional, for large lists. The page number to start. Defaults to first page
            (page = 0). NewsMAN requires it; the SDK sends null when it is left out.
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000. NewsMAN requires it; the SDK sends null when it is
            left out.
        :returns: One page of the segment's subscribers that are subscribed, active and not
            bounced, ordered by subscriber ID
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 11: No user found for list: %s
            - 101: List not found for segment: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "segment.getSubscribers",
            {
                "segment_id": segment_id,
                "start": start,
                "limit": limit,
            },
        )

        return result

    async def mass_anonymise(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Anonymises all subscribers in a segment.

        API operation: segment.massAnonymise (POST)

        :param segment_id: The ID of the segment from which to anonymise the subscribers
        :returns: Always true: the anonymisation is queued and runs in the background; a failure
            is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 141: No such segment with ID: %s. / Segment %s has been deleted. / No such segment
            - 144: Cannot anonymise from this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.massAnonymise",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def mass_deactivate(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Deactivates all subscribers in a segment.

        API operation: segment.massDeactivate (POST)

        :param segment_id: The ID of the segment from which to deactivate the subscribers
        :returns: Always true: the deactivation is queued and runs in the background; a failure is
            returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 141: No such segment with ID: %s. / Segment %s has been deleted. / No such segment
            - 144: Cannot deactivate from this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.massDeactivate",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def mass_unsubscribe(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Unsubscribes all subscribers in a segment.

        API operation: segment.massUnsubscribe (POST)

        :param segment_id: The ID of the segment from which to unsubscribe the subscribers
        :returns: Always true: the unsubscription is queued and runs in the background; a failure
            is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 141: No such segment with ID: %s. / Segment %s has been deleted. / No such segment
            - 144: Cannot unsubscribe from this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.massUnsubscribe",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def refresh(
        self,
        *,
        segment_id: int | str,
    ) -> bool:
        """Triggers a refresh of the segment.

        API operation: segment.refresh (POST)

        :param segment_id: The ID of the segment to be refreshed
        :returns: Always true: the refresh is queued and runs in the background; a failure is
            returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 144: Already running segment %s / Cannot refresh this segment / There are no
              conditions defined in the segment / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.refresh",
            {
                "segment_id": segment_id,
            },
        )

        return result

    async def remove_subscriber(
        self,
        *,
        segment_id: int | str,
        subscriber_id: int | str,
    ) -> bool:
        """Removes a subscriber from the segment.

        API operation: segment.removeSubscriber (POST)

        :param segment_id: The ID of the segment from which to remove the subscriber
        :param subscriber_id: The ID of the subscriber to be removed
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 144: Cannot remove subscriber from this segment / Subscriber and segment do not match

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.removeSubscriber",
            {
                "segment_id": segment_id,
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def search(
        self,
        *,
        list_id: int | str,
        regex: str,
    ) -> list[Any]:
        """Returns a hash array with all available segments for a list found for the search regex.

        API operation: segment.search (GET)

        :param list_id: The ID of the list for which to get the segments
        :param regex: The regex to search by
        :returns: The segments of the list whose name matches regex (all of them when regex is
            empty), newest first
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "segment.search",
            {
                "list_id": list_id,
                "regex": regex,
            },
        )

        return result

    async def update_name(
        self,
        *,
        segment_id: int | str,
        segment_name: str,
    ) -> bool:
        """Updates a segment name.

        API operation: segment.updateName (POST)

        :param segment_id: The ID of the segment for which to update the name
        :param segment_name: The new name of the segment
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 142: Segment name cannot be empty
            - 143: There is already another segment with this name
            - 144: Cannot change name of this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "segment.updateName",
            {
                "segment_id": segment_id,
                "segment_name": segment_name,
            },
        )

        return result


class AsyncSmsApi:
    """The "sms" namespace of the NewsMAN API: sMS campaigns and credits.

    Reached through ``newsman.sms``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def all_campaigns(
        self,
        *,
        list_id: int | str,
        start_date: str | datetime.date | bool,
        stop_date: str | datetime.date | bool,
        status: int | str | bool,
        start: int | str | NotGiven = NOT_GIVEN,
        limit: int | str | NotGiven = NOT_GIVEN,
    ) -> list[Any]:
        """Returns a list of campaigns with status $status between $start_date, $stop_date (inclusive).

        API operation: sms.allCampaigns (GET)

        :param list_id: The ID of the list for which to get the campaigns
        :param start_date: Start of the period between which the campaign was created
        :param stop_date: End of the period between which the campaign was created
        :param status: Status of campaign, as a number or a word (case-insensitive): - `all` or
            `any` - all campaigns (also when empty, null or false) - `-1` or `cancelled` - `0` or
            `unconfirmed` (new) - `1` or `confirmed` (also when true) - `2` or `sending` - `3` or
            `paused` - `4` or `resumed` (resumed sending) - `5` or `sent` (finished) - a comma
            separated combination of the above, eg: `1,5` or `confirmed,sent` Any other value is
            refused with error 1318.
        :param start: Optional, for large lists. The page number to start. Defaults to first page
            (page = 0).
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000.
        :returns: Array with campaigns. Each array item is an hash with keys: campaign_id,
            subject, status, create_date, stats, view_online_link, visual_report_link, segments
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 1318: Invalid status: use -1 to 5 or cancelled, unconfirmed, confirmed, sending,
              paused, resumed, sent, comma separated, or all

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "sms.allCampaigns",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "status": status,
                "start": start,
                "limit": limit,
            },
        )

        return result

    async def campaign_links_clicked(
        self,
        *,
        campaign_id: int | str,
    ) -> list[Any]:
        """Returns links clicked for the specified campaign.

        API operation: sms.campaignLinksClicked (GET)

        :param campaign_id: The ID of the campaign for which to get the clicked links
        :returns: array Array with stats (link, number of clicks, last click time)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 18: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "sms.campaignLinksClicked",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def campaign_stats(
        self,
        *,
        campaign_id: int | str,
    ) -> dict[str, Any]:
        """Returns stats for the specified campaign.

        API operation: sms.campaignStats (GET)

        :param campaign_id: The ID of the campaign for which to get the stats
        :returns: struct Array with stats (send count, send speed, views, clicks, unsubscribes,
            bounces, spam reports, report links)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such campaign with ID: %s
            - 18: Database error

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "sms.campaignStats",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def campaign_status_actions(
        self,
        *,
        campaign_id: int | str,
    ) -> dict[str, Any]:
        """Returns info about the campaign status and actions which may be taken.

        API operation: sms.campaignStatusActions (GET)

        :param campaign_id: The ID of the campaign for which to get the status
        :returns: The campaign's status and the actions available for it
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "sms.campaignStatusActions",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def campaign_subscribers_history(
        self,
        *,
        campaign_id: int | str,
        count: int | str,
        before_timestamp: str,
    ) -> list[Any]:
        """Returns an array with the history entries for the subscribers of a campaign.

        API operation: sms.campaignSubscribersHistory (GET)

        :param campaign_id: The ID of the campaign for which to get the history
        :param count: Number of entries to return, a whole number from 1 to 5000. Any other value
            is refused (error 12).
        :param before_timestamp: Cursor for paging, newest first. Pass the `history_id`
            (recommended) or the `timestamp` of the last entry received; only older entries are
            returned. Only the `history_id` pages exactly: with a `timestamp`, entries written up to
            about 0.1 ms before it may be skipped. A timestamp is seconds with an optional fraction
            (`1503058928`, `1503058928.0391`). Empty, null or 0: start from the newest entry. Any
            other value is refused (error 12).
        :returns: array Hash array, each history item contains the following fields: subscriber_id
            - the subscriber id, email - the subscriber email, newsletter_id - the id the newsletter
            on which the action was made, url - the URL of the link on which the action was made,
            newsletter_subject - the subject the newsletter on which the action was made, date - the
            date of the action (YYYY-mm-dd HH:ii:ss), action - the type of the action (send, view,
            click, bounce, spam, unsubscribe), timestamp - the date of the action as a Unix timestamp
            with a fraction, history_id - the id of the history entry; both can be used for pagination
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such campaign with ID: %s
            - 12: Count must be between 1 and 5000 / Invalid before_timestamp: use seconds with an
              optional fraction, or a history_id

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "sms.campaignSubscribersHistory",
            {
                "campaign_id": campaign_id,
                "count": count,
                "before_timestamp": before_timestamp,
            },
        )

        return result

    async def cancel_campaign(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Cancels a campaign.

        API operation: sms.cancelCampaign (POST)

        :param campaign_id: The ID of the campaign to be cancelled
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Campaign %s can't cancel

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.cancelCampaign",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def confirm_campaign(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Confirms a campaign via API.

        API operation: sms.confirmCampaign (POST)

        :param campaign_id: The ID of the campaign to be confirmed
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 108: Cannot confirm campaign on deactivated list
            - 1312: Campaign %s can't confirm
            - 1316: Campaign confirmation not allowed for this account - account locked / Campaign
              confirmation not allowed for this account - maximum free credits limit has been
              reached / Campaign confirmation not allowed for this account - not enough SMS credits
              / ...

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.confirmCampaign",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def create_campaign(
        self,
        *,
        list_id: int | str,
        text: str | bool,
        view_online_html: str | bool,
        campaign_props: Sequence[Any] | Mapping[str, Any],
    ) -> int | str:
        """Creates a new campaign in this list.

        API operation: sms.createCampaign (POST)

        :param list_id: The list_id in which the campaign is created
        :param text: The text content
        :param view_online_html: The view_online_html content or false if no view_online_html
            present. May be accessed by introducing a view online link.
        :param campaign_props: Hash array with campaign props. Allowed keys are: - `subject` - the
            newsletter subject. will be encoded using encoding. required - `encoding` - the default
            encoding of this campaign (default utf-8). optional - `txt_encoding` - the encoding of the
            text part (default: encoding). optional - `html_encoding` - the encoding of the view
            online html (default: encoding). optional - `use_best_time` - Send to each subscriber at
            the time they are most active (default false). optional - `preheader` - the preview text
            of the view online html. optional - `campaign_name` - the campaign name shown in the
            reports. optional - `link_params_append` - the parameters appended to the tracked links
            (default: the list setting). optional Any other key is ignored.
        :returns: string|int the campaign id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot create campaign
              on deactivated list
            - 201: Internal ERROR. / Internal Database Error.
            - 132: Campaign content validation errors: %s / Missing txt content.
            - 133: Missing subject param.
            - 11004: List is not configured to send SMS messages

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "sms.createCampaign",
            {
                "list_id": list_id,
                "text": text,
                "view_online_html": view_online_html,
                "campaign_props": campaign_props,
            },
        )

        return result

    async def get_by_telephone(
        self,
        *,
        list_id: int | str,
        telephone: str,
    ) -> dict[str, Any]:
        """Returns subscriber data as hash (struct) array.

        API operation: sms.getByTelephone (GET)

        :param list_id: The ID of the list in which to search the subscriber
        :param telephone: The telephone number of the subscriber
        :returns: struct Hash array with subscriber details: - `subscriber_id` - `telephone` -
            `status`: any of subscribed, unsubscribed, bounced, spam, inactivated - `subscribe_date`:
            present if subscribed - `unsubscribe_date`: present if unsubscribed - `bounce_date`:
            present if bounced - `spam_date`: present if spam complaint received - `firstname` -
            `lastname` - `ip` - `props`: hash array with props stored for this subscriber
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 121: Could not load subscriber
            - 123: Cannot use SMS methods on this list / Invalid telephone number '%s'.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "sms.getByTelephone",
            {
                "list_id": list_id,
                "telephone": telephone,
            },
        )

        return result

    async def get_campaign_excluded_segments(
        self,
        *,
        campaign_id: int | str,
    ) -> list[Any]:
        """Returns a hash array with the excluded segments of a campaign.

        API operation: sms.getCampaignExcludedSegments (GET)

        :param campaign_id: The ID of the campaign for which to get the excluded segments
        :returns: array containing the excluded segments ids
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "sms.getCampaignExcludedSegments",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def get_campaign_prop(
        self,
        *,
        campaign_id: int | str,
        prop_name: str,
    ) -> Any:
        """Returns the specified property of a campaign.

        API operation: sms.getCampaignProp (GET)

        :param campaign_id: The ID of the campaign for which to get the property
        :param prop_name: The property name. Allowed is any of: - `from_email` - From Email, ex:
            newsletter@newsmanapp.com - `from_name` - From Name, ex: Newsman Newsletter -
            `replyto_email` - Reply To Email - `replyto_name` - Reply To Name - `campaign_name` - The
            campaign name (showed in the reports)
        :returns: The value of the property, as stored (usually a string)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such campaign with ID: %s
            - 1311: No such prop: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Any = await self._caller.call(
            "sms.getCampaignProp",
            {
                "campaign_id": campaign_id,
                "prop_name": prop_name,
            },
        )

        return result

    async def get_campaign_props(
        self,
        *,
        campaign_id: int | str,
    ) -> dict[str, Any]:
        """Returns a hash array with the properties of a campaign.

        API operation: sms.getCampaignProps (GET)

        :param campaign_id: The ID of the campaign for which to get the properties
        :returns: struct key = value array
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s. / No such campaign with ID: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "sms.getCampaignProps",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def get_campaign_segments(
        self,
        *,
        campaign_id: int | str,
    ) -> list[Any]:
        """Returns a hash array with the segments of a campaign.

        API operation: sms.getCampaignSegments (GET)

        :param campaign_id: The ID of the campaign for which to get the segments
        :returns: array containing the segments ids
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "sms.getCampaignSegments",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def get_current_credits_number(self) -> int:
        """Returns the number of currently available SMS credits.

        API operation: sms.getCurrentCreditsNumber (GET)

        :returns: int The number of currently available SMS credits
        :raises ApiError: When NewsMAN refuses the call
        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call("sms.getCurrentCreditsNumber")

        return result

    async def lists(self) -> list[Any]:
        """Returns a hash array with all available lists of type SMS.

        API operation: sms.lists (GET)

        :returns: An array of lists of type SMS. Each list has 3 entries: list_name, list_id and
            list_type (keys)
        :raises ApiError: When NewsMAN refuses the call
        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call("sms.lists")

        return result

    async def pause_campaign(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Pauses a sending campaign.

        API operation: sms.pauseCampaign (POST)

        :param campaign_id: The ID of the campaign to be paused
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Campaign %s can't pause

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.pauseCampaign",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def restart_campaign(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Restarts a cancelled / sent campaign.

        API operation: sms.restartCampaign (POST)

        :param campaign_id: The ID of the campaign to be restarted
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 1312: Campaign %s can't restart. Only sent campaigns may be restarted

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.restartCampaign",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def resume_campaign(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Resumes a paused campaign.

        API operation: sms.resumeCampaign (POST)

        :param campaign_id: The ID of the campaign to be resumed
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Campaign %s can't resume

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.resumeCampaign",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def save_subscribe(
        self,
        *,
        list_id: int | str,
        telephone: str,
        firstname: str | None = None,
        lastname: str | None = None,
        ip: str,
        props: Mapping[str, Any] | None = None,
    ) -> int | str:
        """Saves / subscribes a subscriber to the list.

        API operation: sms.saveSubscribe (POST)

        :param list_id: The ID of the list in which to save the subscriber
        :param telephone: The telephone number of the subscriber
        :param firstname: The firstname of the subscriber, can be null. NewsMAN requires it; the
            SDK sends null when it is left out.
        :param lastname: The lastname of the subscriber, can be null. NewsMAN requires it; the SDK
            sends null when it is left out.
        :param ip: The ip address of the subscriber
        :param props: Hash array with props (can be later used to build segment criteria) NewsMAN
            requires it; the SDK sends null when it is left out.
        :returns: string|int The subscriber_id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s / We are sorry, subscriptions are
              no longer allowed for this list
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot subscribe to
              deactivated list
            - 201: Internal ERROR. / Internal Database Error.
            - 122: Invalid IP received %s
            - 123: Cannot use SMS methods on this list / Invalid telephone '%s'.
            - 126: Optout telephone received %s
            - 127: Subscriber limit for this account has been reached

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "sms.saveSubscribe",
            {
                "list_id": list_id,
                "telephone": telephone,
                "firstname": firstname,
                "lastname": lastname,
                "ip": ip,
                "props": props,
            },
        )

        return result

    async def save_unsubscribe(
        self,
        *,
        list_id: int | str,
        telephone: str,
        ip: str,
    ) -> int | str:
        """Unsubscribes a telephone from a list.

        API operation: sms.saveUnsubscribe (POST)

        :param list_id: The ID of the list from which to unsubscribe
        :param telephone: The email of the subscriber
        :param ip: The ip address of the action
        :returns: string|int The subscriber id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such subscriber for telephone %s and list_id %s
            - 123: Cannot use SMS methods on this list / Invalid telephone '%s'.
            - 203: Internal ERROR.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "sms.saveUnsubscribe",
            {
                "list_id": list_id,
                "telephone": telephone,
                "ip": ip,
            },
        )

        return result

    async def schedule_campaign(
        self,
        *,
        campaign_id: int | str,
        schedule_time: str,
    ) -> bool:
        """Schedules a campaign to be sent in the future.

        API operation: sms.scheduleCampaign (POST)

        :param campaign_id: The ID of the campaign for which to set the schedule
        :param schedule_time: The schedule UNIVERSAL Time (UTC / GMT+0), format: YYYY-MM-DD
            HH:II:SS
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 201: Internal ERROR. / Internal Database Error.
            - 136: Invalid schedule date/time
            - 137: Invalid schedule date/time
            - 138: Invalid schedule date/time
            - 1312: Campaign %s can't schedule

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.scheduleCampaign",
            {
                "campaign_id": campaign_id,
                "schedule_time": schedule_time,
            },
        )

        return result

    async def send_campaign_confirm(
        self,
        *,
        campaign_id: int | str,
    ) -> bool:
        """Sends a newsletter confirmation mail.

        API operation: sms.sendCampaignConfirm (POST)

        :param campaign_id: The ID of the campaign for which to send the confirmation
        :returns: boolean True if the operation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 1312: Campaign %s can't confirm

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.sendCampaignConfirm",
            {
                "campaign_id": campaign_id,
            },
        )

        return result

    async def sendone(
        self,
        *,
        list_id: int | str,
        text: str,
        to: str,
    ) -> dict[str, Any]:
        """Send one text SMS message to a recipient.

        Send one text SMS message to a recipient

        **Rate limit:** calls to this method are not counted against any limit.

        API operation: sms.sendone (POST)
        Rate limit: not counted against the account limit.

        :param list_id: The ID of the SMS type list from which to send the message
        :param text: The text of the message to be sent
        :param to: The telephone number of the recipient
        :returns: struct Key-value object containing send_id and status
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / Invalid list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 11001: Invalid Message text
            - 11002: Invalid Message Recipient Number
            - 11004: List is not configured to send SMS messages
            - 11005: Not enough remaining SMS credits
            - 11006: Invalid user SMS sending settings
            - 11007: Could not send message / Could not send message | reason: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "sms.sendone",
            {
                "list_id": list_id,
                "text": text,
                "to": to,
            },
        )

        return result

    async def set_campaign_segments(
        self,
        *,
        campaign_id: int | str,
        segment_ids: Sequence[Any],
    ) -> bool:
        """Updates the segments of a campaign.

        Updates the segments of a campaign. Only an unconfirmed campaign can have its segments
        changed

        API operation: sms.setCampaignSegments (POST)

        :param campaign_id: The ID of the campaign for which to update the segments
        :param segment_ids: Array of segment ids (one int per array item)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Campaign %s can't set segments
            - 1314: The campaign is not unconfirmed.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.setCampaignSegments",
            {
                "campaign_id": campaign_id,
                "segment_ids": segment_ids,
            },
        )

        return result

    async def set_excluded_campaign_segments(
        self,
        *,
        campaign_id: int | str,
        segment_ids: Sequence[Any],
    ) -> bool:
        """Updates the excluded segments of a campaign.

        Updates the excluded segments of a campaign. Only an unconfirmed campaign can have its
        segments changed

        API operation: sms.setExcludedCampaignSegments (POST)

        :param campaign_id: The ID of the campaign for which to update the excluded segments
        :param segment_ids: Array of excluded segment ids (one int per array item)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 1312: Campaign %s can't set segments
            - 1314: The campaign is not unconfirmed.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.setExcludedCampaignSegments",
            {
                "campaign_id": campaign_id,
                "segment_ids": segment_ids,
            },
        )

        return result

    async def update_campaign_prop(
        self,
        *,
        campaign_id: int | str,
        prop_name: str,
        prop_value: str,
    ) -> bool:
        """Updates one property of a campaign.

        API operation: sms.updateCampaignProp (POST)

        :param campaign_id: The ID of the campaign for which to update the property
        :param prop_name: The property name to be updated. Can be any of: - `campaign_name` - The
            campaign name (showed in the reports)
        :param prop_value: The new value of the updated property
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.updateCampaignProp",
            {
                "campaign_id": campaign_id,
                "prop_name": prop_name,
                "prop_value": prop_value,
            },
        )

        return result

    async def update_campaign_props(
        self,
        *,
        campaign_id: int | str,
        props: Sequence[Any] | Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a campaign.

        API operation: sms.updateCampaignProps (POST)

        :param campaign_id: The ID of the campaign for which to update the properties
        :param props: Hash array with the updated properties of a list. Allowed keys are: -
            `campaign_name` - The campaign name (showed in the reports)
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 131: No such newsletter with ID: %s.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "sms.updateCampaignProps",
            {
                "campaign_id": campaign_id,
                "props": props,
            },
        )

        return result


class AsyncSubscriberApi:
    """The "subscriber" namespace of the NewsMAN API: individual subscribers within a list.

    Reached through ``newsman.subscriber``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def add_tag(
        self,
        *,
        subscriber_id: int | str,
        tag: str,
    ) -> bool:
        """Adds a tag to a subscriber.

        API operation: subscriber.addTag (POST)

        :param subscriber_id: The ID of the subscriber for which to set the tag
        :param tag: String representing the tag name. It cannot start with `tag_`.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber
            - 124: INTERNAL ERROR / Could not update props / No tag specified / Tag names cannot
              start with tag_

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.addTag",
            {
                "subscriber_id": subscriber_id,
                "tag": tag,
            },
        )

        return result

    async def add_tags(
        self,
        *,
        subscriber_id: int | str,
        tags: Sequence[Any],
    ) -> bool:
        """Adds tags to a subscriber.

        API operation: subscriber.addTags (POST)

        :param subscriber_id: The ID of the subscriber for which to set the tags
        :param tags: Array with tags. A tag name cannot start with `tag_`.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber
            - 124: INTERNAL ERROR / Could not update props / No tags specified / Tag names cannot
              start with tag_

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.addTags",
            {
                "subscriber_id": subscriber_id,
                "tags": tags,
            },
        )

        return result

    async def add_to_segment(
        self,
        *,
        subscriber_id: int | str,
        segment_id: int | str,
    ) -> bool:
        """Adds a subscriber to the segment.

        API operation: subscriber.addToSegment (POST)

        :param subscriber_id: The ID of the subscriber to be added
        :param segment_id: The ID of the segment for which to add the subscriber
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 129: Not allowed for subscriber with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: Could not load subscriber
            - 125: Subscriber and segment do not match
            - 144: Could not add the subscriber to the segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.addToSegment",
            {
                "subscriber_id": subscriber_id,
                "segment_id": segment_id,
            },
        )

        return result

    async def anonymise_email(
        self,
        *,
        list_id: int | str,
        email: str,
    ) -> bool:
        """Anonymises a subscriber (by email) from a list.

        API operation: subscriber.anonymiseEmail (POST)

        :param list_id: The ID of the list from which to anonymise
        :param email: The email of the subscriber
        :returns: boolean True if anonymisation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such subscriber for email %s and list_id %s
            - 123: Invalid email address '%s'.
            - 203: Could not anonymise subscriber: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.anonymiseEmail",
            {
                "list_id": list_id,
                "email": email,
            },
        )

        return result

    async def anonymise_id(
        self,
        *,
        list_id: int | str,
        subscriber_id: str,
    ) -> bool:
        """Anonymises a subscriber (by id) from a list.

        API operation: subscriber.anonymiseId (POST)

        :param list_id: The ID of the list from which to anonymise
        :param subscriber_id: The id of the subscriber
        :returns: boolean True if anonymisation was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such subscriber for subscriber_id %s and list_id %s
            - 203: Could not anonymise subscriber: %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.anonymiseId",
            {
                "list_id": list_id,
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def get(
        self,
        *,
        subscriber_id: int | str,
    ) -> Subscriber:
        """Returns subscriber data as hash (struct) array.

        API operation: subscriber.get (GET)

        :param subscriber_id: The ID of the subscriber for which to get the data
        :returns: struct Hash array with subscriber details: - `subscriber_id` - `email` -
            `status`: any of subscribed, unsubscribed, bounced, spam, inactivated - `subscribe_date`:
            present if subscribed - `unsubscribe_date`: present if unsubscribed - `bounce_date`:
            present if bounced - `spam_date`: present if spam complaint received - `firstname` -
            `lastname` - `ip` - `props`: hash array with props stored for this subscriber
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Subscriber = await self._caller.call(
            "subscriber.get",
            {
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def get_by_email(
        self,
        *,
        list_id: int | str,
        email: str,
    ) -> Subscriber:
        """Returns subscriber data as hash (struct) array.

        API operation: subscriber.getByEmail (GET)

        :param list_id: The ID of the list in which to search the subscriber
        :param email: The email address of the subscriber
        :returns: struct Hash array with subscriber details: - `subscriber_id` - `email` -
            `status`: any of subscribed, unsubscribed, bounced, spam, inactivated - `subscribe_date`:
            present if subscribed - `unsubscribe_date`: present if unsubscribed - `bounce_date`:
            present if bounced - `spam_date`: present if spam complaint received - `firstname` -
            `lastname` - `ip` - `props`: hash array with props stored for this subscriber
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 121: Could not load subscriber
            - 123: Invalid email address '%s'.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: Subscriber = await self._caller.call(
            "subscriber.getByEmail",
            {
                "list_id": list_id,
                "email": email,
            },
        )

        return result

    async def get_profiling_allowed(
        self,
        *,
        subscriber_id: int | str,
    ) -> bool:
        """Returns Gets if profiling is allowed or not for a subscriber.

        API operation: subscriber.getProfilingAllowed (GET)

        :param subscriber_id: The ID of the subscriber for which to get the data
        :returns: boolean The profiling_status
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.getProfilingAllowed",
            {
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def get_subscribers_batch(
        self,
        *,
        list_id: int | str,
        subscribers: Sequence[Any],
    ) -> list[Subscriber]:
        """Retrieves multiple subscribers by email or subscriber_id.

        API operation: subscriber.getSubscribersBatch (GET)

        :param list_id: The ID of the list to which the subscribers belong
        :param subscribers: Array containing emails or subscriber ids
        :returns: array containing data for the found subscribers
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 121: Invalid subscribers array / No subscribers found / The maximum subscriber count
              is 400

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Subscriber] = await self._caller.call(
            "subscriber.getSubscribersBatch",
            {
                "list_id": list_id,
                "subscribers": subscribers,
            },
        )

        return result

    async def history(
        self,
        *,
        subscriber_id: int | str,
    ) -> list[SubscriberEvent]:
        """Returns subscriber action history (last 100 actions) as struct (array with history entries).

        API operation: subscriber.history (GET)

        :param subscriber_id: The ID of the subscriber for which to get the data
        :returns: array The history list for this subscriber. Each history item is a struct made
            of: - `action`: bounce, click, view, subscribe, spam, send, unsubscribe - `date`: action
            date - `meta`: metadata regarding this action (ex: newsletter subject or id, link, etc.).
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[SubscriberEvent] = await self._caller.call(
            "subscriber.history",
            {
                "subscriber_id": subscriber_id,
            },
        )

        return result

    async def init_subscribe(
        self,
        *,
        list_id: int | str,
        email: str,
        firstname: str | None = None,
        lastname: str | None = None,
        ip: str,
        props: Mapping[str, Any] | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> int | str:
        """Inits a confirmed opt in subscribe.

        Inits a confirmed opt in subscribe. Email is sent first to the subscriber with an unique
        link which has to be clicked.

        **Rate limit:** 100 calls per hour.

        API operation: subscriber.initSubscribe (POST)
        Rate limit: 100 calls per hour.

        :param list_id: The ID of the list in which to save the subscription
        :param email: The email of the subscriber
        :param firstname: The firstname of the subscriber, can be null. NewsMAN requires it; the
            SDK sends null when it is left out.
        :param lastname: The lastname of the subscriber, can be null. NewsMAN requires it; the SDK
            sends null when it is left out.
        :param ip: The ip address of the subscriber
        :param props: Hash array with props (can be later used to build segment criteria) NewsMAN
            requires it; the SDK sends null when it is left out.
        :param options: Hash array with options for this init subscribe. Valid keys are: -
            `segments`: array with segment ids where user will be added - `template_id`: string with
            the ID of the template used for sending out the confirmation email. Templates are created
            through the template API. - `form_id`: string with the ID of the form used for
            confirmation email and form settings. Forms are created in the admin. -
            `check_already_subscribed`: Check if the subscriber is already subscribed in the list.
            NewsMAN requires it; the SDK sends null when it is left out.
        :returns: string|int The action id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 10001: No such form found with ID: %s / No such template found with ID: %s / Cannot
              use both template_id and form_id
            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot subscribe to
              deactivated list
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 201: Internal ERROR. / Internal Database Error.
            - 122: Invalid IP received %s
            - 123: Invalid email address '%s'. / The subscription request seems to have been
              submitted by a bot or spam
            - 128: Too many recent requests for this subscriber / Too many requests for this
              subscriber. Can only send once per 10 minutes
            - 130: Subscriber is already subscribed
            - 144: Cannot subscribe to this segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "subscriber.initSubscribe",
            {
                "list_id": list_id,
                "email": email,
                "firstname": firstname,
                "lastname": lastname,
                "ip": ip,
                "props": props,
                "options": options,
            },
        )

        return result

    async def init_unsubscribe(
        self,
        *,
        list_id: int | str,
        email: str,
        options: Mapping[str, Any] | None = None,
    ) -> bool:
        """Inits an unsubscribe request.

        Inits an unsubscribe request. An email with an unsubscribe confirmation link is sent to the
        subscriber

        API operation: subscriber.initUnsubscribe (POST)

        :param list_id: The ID of the list from which to unsubscribe
        :param email: The email of the subscriber
        :param options: Hash array with options for this unsubscribe init request. Valid keys are:
            - `template_id`: string|int with the specific template used for sending out the
            unsubscribe confirmation email NewsMAN requires it; the SDK sends null when it is left
            out.
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 10001: No such template found with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such email found
            - 126: This email is not active
            - 203: Internal error.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.initUnsubscribe",
            {
                "list_id": list_id,
                "email": email,
                "options": options,
            },
        )

        return result

    async def remove_from_segment(
        self,
        *,
        subscriber_id: int | str,
        segment_id: int | str,
    ) -> bool:
        """Removes a subscriber from a segment.

        API operation: subscriber.removeFromSegment (POST)

        :param subscriber_id: The ID of the subscriber to be removed
        :param segment_id: The ID of the segment from which to remove the subscriber
        :returns: boolean True if the removal was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 141: No such segment with ID: %s. / Segment %s has been deleted.
            - 129: Not allowed for subscriber with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: Could not load subscriber
            - 125: Subscriber and segment do not match
            - 144: Could not remove the subscriber from the segment

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.removeFromSegment",
            {
                "subscriber_id": subscriber_id,
                "segment_id": segment_id,
            },
        )

        return result

    async def remove_tag(
        self,
        *,
        subscriber_id: int | str,
        tag: str,
    ) -> bool:
        """Removes a tag from a subscriber.

        API operation: subscriber.removeTag (POST)

        :param subscriber_id: The ID of the subscriber for which to set the tags
        :param tag: The tag name. It cannot start with `tag_`.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 124: No tag specified / No tags specified / Tag names cannot start with tag_

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.removeTag",
            {
                "subscriber_id": subscriber_id,
                "tag": tag,
            },
        )

        return result

    async def remove_tags(
        self,
        *,
        subscriber_id: int | str,
        tags: Sequence[Any],
    ) -> bool:
        """Removes tags from a subscriber.

        API operation: subscriber.removeTags (POST)

        :param subscriber_id: The ID of the subscriber for which to set the tags
        :param tags: Array with tags. A tag name cannot start with `tag_`.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 124: No tags specified / Tag names cannot start with tag_

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.removeTags",
            {
                "subscriber_id": subscriber_id,
                "tags": tags,
            },
        )

        return result

    async def save_subscribe(
        self,
        *,
        list_id: int | str,
        email: str,
        firstname: str | None = None,
        lastname: str | None = None,
        ip: str,
        props: Mapping[str, Any] | None = None,
    ) -> int | str:
        """Saves / subscribes a subscriber to the list.

        API operation: subscriber.saveSubscribe (POST)

        :param list_id: The ID of the list in which to save the subscriber
        :param email: The email of the subscriber
        :param firstname: The firstname of the subscriber, can be null. NewsMAN requires it; the
            SDK sends null when it is left out.
        :param lastname: The lastname of the subscriber, can be null. NewsMAN requires it; the SDK
            sends null when it is left out.
        :param ip: The ip address of the subscriber
        :param props: Hash array with props (can be later used to build segment criteria). Tags
            may be specified by adding the tag_ prefix to the key of a prop, eg: tag_city NewsMAN
            requires it; the SDK sends null when it is left out.
        :returns: string|int The subscriber_id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list %s / We are sorry, subscriptions are
              no longer allowed for this list
            - 108: List %s has been deleted / Not allowed for list_id = %s / Cannot subscribe to
              deactivated list
            - 201: Internal ERROR. / Internal Database Error.
            - 122: Invalid IP received %s
            - 123: Invalid email address %s / Invalid email address '%s'. / The subscription request
              seems to have been submitted by a bot or spam
            - 126: Optout email received %s
            - 127: Subscriber limit for this account has been reached
            - 128: Too many requests for this subscriber. Can only send once per 10 minutes

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "subscriber.saveSubscribe",
            {
                "list_id": list_id,
                "email": email,
                "firstname": firstname,
                "lastname": lastname,
                "ip": ip,
                "props": props,
            },
        )

        return result

    async def save_unsubscribe(
        self,
        *,
        list_id: int | str,
        email: str,
        ip: str,
    ) -> int | str:
        """Unsubscribes an email from a list.

        API operation: subscriber.saveUnsubscribe (POST)

        :param list_id: The ID of the list from which to unsubscribe
        :param email: The email of the subscriber
        :param ip: The ip address of the action
        :returns: string|int The subscriber id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such subscriber for email %s and list_id %s
            - 122: Invalid IP received %s
            - 203: Internal ERROR.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "subscriber.saveUnsubscribe",
            {
                "list_id": list_id,
                "email": email,
                "ip": ip,
            },
        )

        return result

    async def save_unsubscribe_by_id(
        self,
        *,
        list_id: int | str,
        subscriber_id: int | str,
        ip: str,
    ) -> int | str:
        """Unsubscribes an abonat from a list.

        API operation: subscriber.saveUnsubscribeById (POST)

        :param list_id: The ID of the list from which to unsubscribe
        :param subscriber_id: The ID of the subscriber
        :param ip: The ip address of the action
        :returns: string|int The subscriber id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: No such subscriber for email %s and list_id %s / No such subscriber for id %s and
              list_id %s
            - 122: Invalid IP received %s
            - 203: Internal ERROR.

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int | str = await self._caller.call(
            "subscriber.saveUnsubscribeById",
            {
                "list_id": list_id,
                "subscriber_id": subscriber_id,
                "ip": ip,
            },
        )

        return result

    async def search(
        self,
        *,
        list_id: int | str,
        keywords: str,
        status: str,
        since: str | datetime.date | None = None,
        start: int | None = None,
        limit: int | None = None,
    ) -> list[SubscriberSearchResult]:
        """Returns the subscribers matching keywords, status and since (optional) for a list.

        API operation: subscriber.search (GET)

        :param list_id: The ID of the list for which to get the subscribers
        :param keywords: They keywords to search by
        :param status: Can be: subscribed, unsubscribed, bounced, spam, inactivated (lowercase)
        :param since: Date since joining the list (>=), UTC date, format: YYYY-MM-DD HH:mm:ss
            NewsMAN requires it; the SDK sends null when it is left out.
        :param start: Optional, for large lists. The page number to start. Defaults to first page
            (page = 0). NewsMAN requires it; the SDK sends null when it is left out.
        :param limit: Optional, for large lists. The number of results to return per page.
            Defaults to 100. Upper limit is 1000. NewsMAN requires it; the SDK sends null when it is
            left out.
        :returns: array Hash array, each array item has: subscriber_id, email, date (refering to
            status, can be: subscribe, unsubscribe, bounce, spam and some times inactivated date).
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 137: Invalid date/time
            - 801: Database error / Please start from the first page and traverse pages
              consecutively. The first page is 0

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[SubscriberSearchResult] = await self._caller.call(
            "subscriber.search",
            {
                "list_id": list_id,
                "keywords": keywords,
                "status": status,
                "since": since,
                "start": start,
                "limit": limit,
            },
        )

        return result

    async def set_profiling_allowed(
        self,
        *,
        subscriber_id: int | str,
        profiling_status: int | str,
    ) -> bool:
        """Sets if profiling is allowed or not for a subscriber.

        API operation: subscriber.setProfilingAllowed (POST)

        :param subscriber_id: The ID of the subscriber for which to update the profiling
        :param profiling_status: The profiling status for the subscriber. Allowed values are 0 or
            1
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.setProfilingAllowed",
            {
                "subscriber_id": subscriber_id,
                "profiling_status": profiling_status,
            },
        )

        return result

    async def update(
        self,
        *,
        subscriber_id: int | str,
        email: str | None = None,
        firstname: str | None = None,
        lastname: str | None = None,
    ) -> bool:
        """Updates email, firstname or lastname for a subscriber.

        API operation: subscriber.update (POST)

        :param subscriber_id: The ID of the subscriber to be updated
        :param email: The new email of the subscriber NewsMAN requires it; the SDK sends null when
            it is left out.
        :param firstname: The firstname NewsMAN requires it; the SDK sends null when it is left
            out.
        :param lastname: The lastname NewsMAN requires it; the SDK sends null when it is left out.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 201: Internal ERROR. / Internal Database Error.
            - 121: Could not load subscriber
            - 123: Invalid email address '%s'. / There is already another subscriber with the same
              email address

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.update",
            {
                "subscriber_id": subscriber_id,
                "email": email,
                "firstname": firstname,
                "lastname": lastname,
            },
        )

        return result

    async def update_prop(
        self,
        *,
        subscriber_id: int | str,
        prop_name: str,
        prop_value: str,
    ) -> bool:
        """Updates one property of a subscriber.

        API operation: subscriber.updateProp (POST)

        :param subscriber_id: The ID of the subscriber for which to update the property
        :param prop_name: The property name to be updated.
        :param prop_value: The new value of the updated property
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber
            - 124: INTERNAL ERROR / Could not update props

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.updateProp",
            {
                "subscriber_id": subscriber_id,
                "prop_name": prop_name,
                "prop_value": prop_value,
            },
        )

        return result

    async def update_props(
        self,
        *,
        subscriber_id: int | str,
        props: Mapping[str, Any],
    ) -> bool:
        """Updates the properties of a subscriber.

        API operation: subscriber.updateProps (POST)

        :param subscriber_id: The ID of the subscriber for which to update the properties
        :param props: Hash array with props (can be later used to build segment criteria).
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 129: Not allowed for subscriber with ID: %s
            - 121: Could not load subscriber
            - 124: INTERNAL ERROR / Could not update props

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.updateProps",
            {
                "subscriber_id": subscriber_id,
                "props": props,
            },
        )

        return result

    async def update_props_batch(
        self,
        *,
        list_id: int | str,
        subscribers: Mapping[str, Any],
    ) -> bool:
        """Updates the properties of an array of subscribers.

        API operation: subscriber.updatePropsBatch (POST)

        :param list_id: The ID of the list to which belong the subscribers whose props are to be
            updated
        :param subscribers: A key / value array with items, the key is the subscriber_id (numeric
            id or email) and the value is an array with props to update. Each prop item is a key /
            value array (the key is the prop name). A maximum of 200 subscribers are allowed, each
            having a maximum of 20 props.
        :returns: boolean True if update was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 121: Invalid subscribers array / No subscribers for update / The maximum subscriber
              count is 400
            - 124: %s / Could not update prop: %s / Invalid props for subscriber %s / The maximum
              prop count for a subscriber is 20

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "subscriber.updatePropsBatch",
            {
                "list_id": list_id,
                "subscribers": subscribers,
            },
        )

        return result


class AsyncTransactionalApi:
    """The "transactional" namespace of the NewsMAN API: transactional email sending and its
    account.

    Reached through ``newsman.transactional``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def account_history(
        self,
        *,
        list_id: int | str,
        date: str | datetime.date | NotGiven = NOT_GIVEN,
        action_type: str | NotGiven = NOT_GIVEN,
        count: int | str | NotGiven = NOT_GIVEN,
        before_timestamp: int | str | NotGiven = NOT_GIVEN,
        tag: int | str | NotGiven = NOT_GIVEN,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[TransactionalEvent]:
        """Returns an array of actions, sorted in descending order, for a SMTP account.

        API operation: transactional.accountHistory (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param date: If date is present it must be in format YYYY-mm-dd in your local timezone and
            it limits the results to that specific day (eg: usefull when listing by days). If not
            present “before_timestamp” is used only. (optional)
        :param action_type: Filter results to a specific action type. Can be send, view, click,
            unsub, bounce, spam, reject (optional)
        :param count: Limit the number of results (must be between 50 and 10000 inclusive),
            default: 50
        :param before_timestamp: Timestamp (seconds since epoch) used to navigate between the
            results. If not present current time is used. (optional)
        :param tag: Limit the search for this tag only (optional)
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the history
            (optional).
        :returns: Array containing actions, sorted in descending order, for a SMTP account
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17016: The account history could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[TransactionalEvent] = await self._caller.call(
            "transactional.accountHistory",
            {
                "list_id": list_id,
                "date": date,
                "action_type": action_type,
                "count": count,
                "before_timestamp": before_timestamp,
                "tag": tag,
                "account_id": account_id,
            },
        )

        return result

    async def account_stats(
        self,
        *,
        list_id: int | str,
        start_date: str | datetime.date,
        stop_date: str | datetime.date,
        unit: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns stats for a SMTP account in a given period, grouped by unit.

        API operation: transactional.accountStats (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param start_date: The start of the period for which to fetch the stats (date or
            datetime).
        :param stop_date: The stop of the period for which to fetch the stats (date or datetime).
        :param unit: The group method. Can be either days or hours.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the stats
            (optional).
        :returns: Struct containing the stats for a SMTP account between “start_date” and
            “stop_date” grouped by “unit”
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17015: The account stats could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.accountStats",
            {
                "list_id": list_id,
                "start_date": start_date,
                "stop_date": stop_date,
                "unit": unit,
                "account_id": account_id,
            },
        )

        return result

    async def account_tag_create(
        self,
        *,
        list_id: int | str,
        tag: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns an array containing the info of the added tag.

        API operation: transactional.accountTagCreate (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param tag: The name of the tag to be added.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the tags
            (optional).
        :returns: struct Key-value object containing the info of the added tag
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17011: The tag could not be added: [error_reason]
            - 17012: Invalid tag

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.accountTagCreate",
            {
                "list_id": list_id,
                "tag": tag,
                "account_id": account_id,
            },
        )

        return result

    async def account_tag_delete(
        self,
        *,
        list_id: int | str,
        tag: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns an array containing the info of the deleted tag.

        API operation: transactional.accountTagDelete (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param tag: The name of the tag to be deleted.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the tags
            (optional).
        :returns: struct Key-value object containing the info of the deleted tag
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17012: Invalid tag
            - 17013: The tag could not be deleted: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.accountTagDelete",
            {
                "list_id": list_id,
                "tag": tag,
                "account_id": account_id,
            },
        )

        return result

    async def account_tag_stats(
        self,
        *,
        list_id: int | str,
        tag: str,
        start_date: str | datetime.date,
        stop_date: str | datetime.date,
        unit: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns stats for a tag in a given period, grouped by unit.

        API operation: transactional.accountTagStats (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param tag: The name of the tag for which to fetch stats.
        :param start_date: The start of the period for which to fetch the stats (date or
            datetime).
        :param stop_date: The stop of the period for which to fetch the stats (date or datetime).
        :param unit: The group method. Can be either days or hours.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the stats
            (optional).
        :returns: Struct containing the stats for a tag between “start_date” and “stop_date”
            grouped by “unit”
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17012: Invalid tag
            - 17014: The tag stats could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.accountTagStats",
            {
                "list_id": list_id,
                "tag": tag,
                "start_date": start_date,
                "stop_date": stop_date,
                "unit": unit,
                "account_id": account_id,
            },
        )

        return result

    async def account_tags(
        self,
        *,
        list_id: int | str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[Any]:
        """Returns an array containing the account tags.

        API operation: transactional.accountTags (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the tags
            (optional).
        :returns: Array containing the tags of the account
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17010: The tags could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "transactional.accountTags",
            {
                "list_id": list_id,
                "account_id": account_id,
            },
        )

        return result

    async def email_add_reject_status_type(
        self,
        *,
        list_id: int | str,
        email: str,
        reject_type: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> int:
        """Adds a reject status type for an email.

        Adds a reject status type for an email. A message will be rejected if an email has a count
        of at least 1 for the status types spam, unsub, hardbounce. It will also be rejected if the
        status bounce (softbounce eg: out of storage space) exceeds 10. The response is an int with
        the new value of the status.

        API operation: transactional.emailAddRejectStatusType (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param email: The email for which to add the reject status
        :param reject_type: The reject status to be added. Can be one of: unsub, spam, bounce,
            hardbounce
        :param account_id: The id of a specific SMTP ACCOUNT in which to add the email reject
            status (optional).
        :returns: INT containing the new reject status value
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17019: The email reject status could not be added: [error_reason]
            - 17020: Invalid reject type

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: int = await self._caller.call(
            "transactional.emailAddRejectStatusType",
            {
                "list_id": list_id,
                "email": email,
                "reject_type": reject_type,
                "account_id": account_id,
            },
        )

        return result

    async def email_get_reject_status(
        self,
        *,
        list_id: int | str,
        email: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns info about the reject status of an email.

        Returns info about the reject status of an email. The response is a dict with the keys:
        unsub, hardbounce, spam, bounce. A message will be rejected if an email has a count of at
        least 1 for the status types spam, unsub, hardbounce. It will also be rejected if the status
        bounce (softbounce eg: out of storage space) exceeds 10.

        API operation: transactional.emailGetRejectStatus (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param email: The email for which to fetch the reject status info
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the email reject
            status info (optional).
        :returns: Dict containing the following keys: unsub, hardbounce, spam, bounce
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17018: The email reject status could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.emailGetRejectStatus",
            {
                "list_id": list_id,
                "email": email,
                "account_id": account_id,
            },
        )

        return result

    async def email_history(
        self,
        *,
        list_id: int | str,
        email: str,
        count: int | str | NotGiven = NOT_GIVEN,
        before_timestamp: int | str | NotGiven = NOT_GIVEN,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[TransactionalEvent]:
        """Returns an array of actions, sorted in descending order, for an email address.

        API operation: transactional.emailHistory (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param email: The email for which to fetch the history
        :param count: Limit the number of results (must be between 50 and 10000 inclusive),
            default: 50
        :param before_timestamp: Timestamp (seconds since epoch) used to navigate between the
            results. If not present current time is used. (optional)
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the email history
            (optional).
        :returns: Array containing actions, sorted in descending order, for an email address
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17017: The email history could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[TransactionalEvent] = await self._caller.call(
            "transactional.emailHistory",
            {
                "list_id": list_id,
                "email": email,
                "count": count,
                "before_timestamp": before_timestamp,
                "account_id": account_id,
            },
        )

        return result

    async def email_remove_reject_status_types(
        self,
        *,
        list_id: int | str,
        email: str,
        reject_types: str | Sequence[Any],
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Removes reject status types for an email.

        Removes reject status types for an email. A message will be rejected if an email has a count
        of at least 1 for the status types spam, unsub, hardbounce. It will also be rejected if the
        status bounce (softbounce eg: out of storage space) exceeds 10. The response is the string
        OK.

        API operation: transactional.emailRemoveRejectStatusTypes (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param email: The email for which to remove the reject status
        :param reject_types: The reject status types to remove. Can be the string ALL (for all
            status types) or an array containing one or more of: unsub, spam, bounce, hardbounce
        :param account_id: The id of a specific SMTP ACCOUNT in which to remove the email reject
            status (optional).
        :returns: Struct A dict containing the keys: user_id (string), removed (boolean), accounts
            (array), email (string)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17020: Invalid reject type
            - 17021: The email reject status could not be removed: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.emailRemoveRejectStatusTypes",
            {
                "list_id": list_id,
                "email": email,
                "reject_types": reject_types,
                "account_id": account_id,
            },
        )

        return result

    async def message_send(
        self,
        *,
        list_id: int | str,
        message: Sequence[Any] | Mapping[str, Any],
        recipients: Sequence[Any] | Mapping[str, Any],
        params: bool | Sequence[Any] | Mapping[str, Any],
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[SendResult]:
        """Sends a mail message over http API.

        Sends a mail message over http API. The SMTP account will be chosen based on the from
        address of the list or a specific account may be sent.

        API operation: transactional.messageSend (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param message: Array containing the info of the message to be sent. The array must
            contain the following keys: - `from_name` - `from_email` - `html` or `text` - `subject`
            Optional keys: - `headers` - `template_engine` - `images` - `attachments`
        :param recipients: Array containing the message recipients. Each item must be an array
            with the following keys: - `email` (required) - `name` (optional, may be empty string) -
            `params` (optional - key / value array with props)
        :param params: Array containing global parameters for the template. May be null or false.
        :param account_id: The id of a specific SMTP ACCOUNT through which to send (optional).
        :returns: Array containing a list of dict items (email, status, reason, send_id) for each
            recipient
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17001: Message may not be empty
            - 17002: Recipients may not be empty
            - 17005: Could not send message: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[SendResult] = await self._caller.call(
            "transactional.messageSend",
            {
                "list_id": list_id,
                "message": message,
                "recipients": recipients,
                "params": params,
                "account_id": account_id,
            },
        )

        return result

    async def message_send_raw(
        self,
        *,
        list_id: int | str,
        mime_message: str,
        recipients: Sequence[Any] | Mapping[str, Any],
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[SendResult]:
        """Sends a mail message over http API.

        Sends a mail message over http API. The SMTP account will be chosen based on the from
        address of the list or a specific account may be sent.

        API operation: transactional.messageSendRaw (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param mime_message: The mime encoded message
        :param recipients: Array of the recipients' email addresses, as strings (for example
            `["john@example.com"]`). Names and per-recipient params aren't supported here: the MIME
            message carries its own headers. An item that isn't a non-empty string is refused with
            error 17002.
        :param account_id: The id of a specific SMTP ACCOUNT through which to send (optional).
        :returns: Array containing a list of dict items (email, status, reason, send_id) for each
            recipient
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17001: Message may not be empty
            - 17002: Recipients may not be empty / Recipients must be email address strings
            - 17005: Could not send message: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[SendResult] = await self._caller.call(
            "transactional.messageSendRaw",
            {
                "list_id": list_id,
                "mime_message": mime_message,
                "recipients": recipients,
                "account_id": account_id,
            },
        )

        return result

    async def message_send_template(
        self,
        *,
        list_id: int | str,
        message: Sequence[Any] | Mapping[str, Any],
        recipients: Sequence[Any] | Mapping[str, Any],
        params: bool | Sequence[Any] | Mapping[str, Any],
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> list[SendResult]:
        """Sends a mail message over http API using a stored template.

        Sends a mail message over http API using a stored template. The SMTP account will be chosen
        based on the from address of the list or a specific account may be sent.

        API operation: transactional.messageSendTemplate (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param message: Array containing the info of the message to be sent. The array must
            contain the following keys: - `from_name` - `from_email` - `template_id` or
            `html_template_id` or `text_template_id` - `subject` Optional keys: - `headers` -
            `template_engine` - `images` - `attachments`
        :param recipients: Array containing the message recipients. Each item must be an array
            with the following keys: - `email` (required) - `name` (optional, may be empty string) -
            `params` (optional - key / value array with props)
        :param params: Array containing global parameters for the template. May be null or false.
        :param account_id: The id of a specific SMTP ACCOUNT through which to send (optional).
        :returns: Array containing a list of dict items (email, status, reason, send_id) for each
            recipient
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17001: Message may not be empty
            - 17002: Recipients may not be empty
            - 17005: Could not send message: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[SendResult] = await self._caller.call(
            "transactional.messageSendTemplate",
            {
                "list_id": list_id,
                "message": message,
                "recipients": recipients,
                "params": params,
                "account_id": account_id,
            },
        )

        return result

    async def template_all(
        self,
        *,
        list_id: int | str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns a dict with the templates for this account (keys are template ids).

        API operation: transactional.templateAll (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the templates
            (optional).
        :returns: Dict containing a list with the templates for this account
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17006: The templates could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.templateAll",
            {
                "list_id": list_id,
                "account_id": account_id,
            },
        )

        return result

    async def template_delete(
        self,
        *,
        list_id: int | str,
        template_id: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> bool:
        """Deletes a template from an account.

        API operation: transactional.templateDelete (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param template_id: The ID of the template which is to be deleted
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the template
            (optional).
        :returns: boolean True if the deletion was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17007: The template could not be deleted: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "transactional.templateDelete",
            {
                "list_id": list_id,
                "template_id": template_id,
                "account_id": account_id,
            },
        )

        return result

    async def template_get(
        self,
        *,
        list_id: int | str,
        template_id: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns a dict containing the template data: type, content.

        API operation: transactional.templateGet (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param template_id: The ID of the template which is to be fetched
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the template
            (optional).
        :returns: Dict containing the template data: type, content
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17006: The template could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.templateGet",
            {
                "list_id": list_id,
                "template_id": template_id,
                "account_id": account_id,
            },
        )

        return result

    async def template_render(
        self,
        *,
        list_id: int | str,
        template_id: str,
        template_engine: str,
        params: Sequence[Any] | Mapping[str, Any],
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> dict[str, Any]:
        """Returns a dict with the rendered HTML code in the key: content.

        API operation: transactional.templateRender (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param template_id: The ID of the template which is to be fetched and rendered
        :param template_engine: The templateing engine. Currently can only be handlebars.
        :param params: Array containing parameters for rendering the template.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch and render the
            template (optional).
        :returns: Dict with the rendered HTML code in the key: content
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17006: The template could not be fetched: [error_reason]

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "transactional.templateRender",
            {
                "list_id": list_id,
                "template_id": template_id,
                "template_engine": template_engine,
                "params": params,
                "account_id": account_id,
            },
        )

        return result

    async def template_save(
        self,
        *,
        list_id: int | str,
        template_id: str,
        type: str,
        content: str,
        account_id: str | bool | NotGiven = NOT_GIVEN,
    ) -> bool:
        """Saves a template to an account.

        API operation: transactional.templateSave (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param template_id: The ID of the template which is to be saved
        :param type: The type of the content. Could be either text or html.
        :param content: The body of the template.
        :param account_id: The id of a specific SMTP ACCOUNT from which to fetch the template
            (optional).
        :returns: boolean True if the deletion was ok, false otherwise
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 17003: Could not find the SMTP account
            - 17004: The SMTP account is inactive
            - 17008: The template could not be saved: [error_reason]
            - 17009: Content may not be empty / Type must be either text or html

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "transactional.templateSave",
            {
                "list_id": list_id,
                "template_id": template_id,
                "type": type,
                "content": content,
                "account_id": account_id,
            },
        )

        return result


class AsyncWebhookApi:
    """The "webhook" namespace of the NewsMAN API: list webhooks (NewsMAN to your endpoint).

    Reached through ``newsman.webhook``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def get_list_webhook(
        self,
        *,
        list_id: int | str,
    ) -> dict[str, Any]:
        """Returns a hash array with the webhook settings of a list.

        API operation: webhook.getListWebhook (GET)

        :param list_id: The ID of the list for which to get the settings
        :returns: The list's webhook settings
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: dict[str, Any] = await self._caller.call(
            "webhook.getListWebhook",
            {
                "list_id": list_id,
            },
        )

        return result

    async def remove_list_webhook(
        self,
        *,
        list_id: int | str,
    ) -> bool:
        """Removes webhook settings from a list.

        API operation: webhook.removeListWebhook (POST)

        :param list_id: The ID of the list for which to remove the webhook settings
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "webhook.removeListWebhook",
            {
                "list_id": list_id,
            },
        )

        return result

    async def set_list_webhook(
        self,
        *,
        list_id: int | str,
        webhook_url: str,
        events: Sequence[Any] | Mapping[str, Any],
        webhook_secret: str | NotGiven = NOT_GIVEN,
        webhook_whatsapp_url: str | NotGiven = NOT_GIVEN,
        webhook_whatsapp_secret: str | NotGiven = NOT_GIVEN,
    ) -> bool:
        """Sets the webhook of a list: its URL and the events it receives.

        Sets the webhook of a list: its URL and the events it receives. WhatsApp messages can go to
        a separate HTTPS URL with its own Bearer secret (webhook_whatsapp_url and
        webhook_whatsapp_secret).

        API operation: webhook.setListWebhook (POST)

        :param list_id: The ID of the list for which to activate webhook settings
        :param webhook_url: The URL of the webhook where data will be sent. Required in every
            call, also when only the WhatsApp settings change
        :param events: The events for which to send data. Each value is one of: "import",
            "subscribe", "newsletter_status", "unsub", "spam", "bounce", "view", "click" or
            "whatsapp". When the list has a webhook_whatsapp_url, "whatsapp" sends it the messages
            received and those sent from the NewsMAN manager or the WhatsApp Business app,
            near-instantly, as JSON with the Bearer secret. Otherwise only the messages received are
            sent, to webhook_url together with the other events. "whatsapp_echo" is an older name for
            "whatsapp", used only with a webhook_whatsapp_url; "whatsapp_status" is accepted, but
            nothing is sent for it
        :param webhook_secret: (Deprecated) Use webhook_whatsapp_url and webhook_whatsapp_secret.
            While the list has no webhook_whatsapp_url, setting this secret makes an https webhook_url
            receive the WhatsApp messages as webhook_whatsapp_url would. If missing or empty, the
            stored secret is kept; removeListWebhook removes it
        :param webhook_whatsapp_url: (Optional) Separate HTTPS URL that receives the list's
            WhatsApp messages of type text, image, document, audio, video and sticker. Messages of
            other types (such as locations, buttons, interactive replies, contacts and reactions) are
            not sent. If missing, the stored URL is kept; an empty string removes the stored URL and
            its secret
        :param webhook_whatsapp_secret: (Optional) Bearer secret sent to webhook_whatsapp_url.
            Required when that URL is new or changed. If missing or empty, the stored secret is kept;
            sent without the URL, it replaces the secret of the stored URL
        :returns: Always true; a failure is returned as an error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 206: Invalid webhook_whatsapp_secret: must not contain spaces or control characters
            - 1901: Missing webhook url or events / Missing webhook_whatsapp_secret for WhatsApp
              omnichannel / Missing webhook_whatsapp_url for WhatsApp omnichannel
            - 1902: Invalid webhook url
            - 1903: Invalid webhook event

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "webhook.setListWebhook",
            {
                "list_id": list_id,
                "webhook_url": webhook_url,
                "events": events,
                "webhook_secret": webhook_secret,
                "webhook_whatsapp_url": webhook_whatsapp_url,
                "webhook_whatsapp_secret": webhook_whatsapp_secret,
            },
        )

        return result


class AsyncWhatsappApi:
    """The "whatsapp" namespace of the NewsMAN API: whatsApp template messaging.

    Reached through ``newsman.whatsapp``.
    """

    __slots__ = ("_caller",)

    def __init__(self, caller: AsyncApiCaller) -> None:
        self._caller = caller

    async def delete_template_draft(
        self,
        *,
        list_id: int | str,
        template_name: str,
    ) -> bool:
        """Deletes local draft metadata for a WhatsApp template.

        API operation: whatsapp.deleteTemplateDraft (POST)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :returns: boolean True if the delete succeeded
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 304: Missing template_name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "whatsapp.deleteTemplateDraft",
            {
                "list_id": list_id,
                "template_name": template_name,
            },
        )

        return result

    async def delete_template_mapping(
        self,
        *,
        list_id: int | str,
        template_name: str,
    ) -> bool:
        """Deletes the variable mapping for a WhatsApp template.

        API operation: whatsapp.deleteTemplateMapping (POST)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :returns: boolean True if the delete succeeded
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 304: Missing template_name / WhatsApp not configured for this list (missing
              business_id)

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: bool = await self._caller.call(
            "whatsapp.deleteTemplateMapping",
            {
                "list_id": list_id,
                "template_name": template_name,
            },
        )

        return result

    async def get_catalog_status(
        self,
        *,
        list_id: int | str,
    ) -> list[Any] | dict[str, Any]:
        """Returns the sync status of the list's Meta product catalog that NewsMAN keeps from a product
        feed: whether a catalog and a feed are linked, whether sync is enabled, its last state, time
        and product count.

        Returns the sync status of the list's Meta product catalog that NewsMAN keeps from a product
        feed: whether a catalog and a feed are linked, whether sync is enabled, its last state, time
        and product count. Read-only.

        API operation: whatsapp.getCatalogStatus (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :returns: struct|array Object with has_catalog, has_feed, catalog_id, catalog_name,
            feed_id, feed_name, sync_enabled, sync_status, synced_at, product_count and sync_error
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.getCatalogStatus",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_default_phone_number(
        self,
        *,
        list_id: int | str,
    ) -> list[Any] | dict[str, Any]:
        """Returns the default WhatsApp phone number for a list and the available phone numbers.

        API operation: whatsapp.getDefaultPhoneNumber (GET)

        :param list_id: The ID of the list for which to read the WhatsApp configuration
        :returns: struct|array An object with default_phone_number_id and available_phone_numbers
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.getDefaultPhoneNumber",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_mapping_options(
        self,
        *,
        list_id: int | str,
    ) -> list[Any] | dict[str, Any]:
        """Returns allowed mapping keys for a list (built-ins + custom list fields).

        Returns allowed mapping keys for a list (built-ins + custom list fields). Tags and the
        variables NewsMAN uses internally are not included

        API operation: whatsapp.getMappingOptions (GET)

        :param list_id: The list ID
        :returns: struct|array Object {key: label}
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.getMappingOptions",
            {
                "list_id": list_id,
            },
        )

        return result

    async def get_template_draft(
        self,
        *,
        list_id: int | str,
        template_name: str,
    ) -> list[Any] | dict[str, Any] | None:
        """Reads local draft metadata for a WhatsApp template.

        Reads local draft metadata for a WhatsApp template. Returns null if none exists.

        API operation: whatsapp.getTemplateDraft (GET)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :returns: struct|array|null Draft document or null
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 304: Missing template_name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] | None = await self._caller.call(
            "whatsapp.getTemplateDraft",
            {
                "list_id": list_id,
                "template_name": template_name,
            },
        )

        return result

    async def get_template_mapping(
        self,
        *,
        list_id: int | str,
        template_name: str,
    ) -> list[Any] | dict[str, Any] | None:
        """Reads the stored variable mapping for a WhatsApp template.

        Reads the stored variable mapping for a WhatsApp template. Returns null if none exists.

        API operation: whatsapp.getTemplateMapping (GET)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :returns: struct|array|null Mapping document or null
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 304: Missing template_name / WhatsApp not configured for this list (missing
              business_id)

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] | None = await self._caller.call(
            "whatsapp.getTemplateMapping",
            {
                "list_id": list_id,
                "template_name": template_name,
            },
        )

        return result

    async def list_catalog_products(
        self,
        *,
        list_id: int | str,
        limit: int | NotGiven = NOT_GIVEN,
        offset: int | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Lists the products NewsMAN has cached from the list's Meta catalog - the retailer_ids
        accepted by sendMpmTemplate - with title and availability, paged by limit and offset.

        Lists the products NewsMAN has cached from the list's Meta catalog - the retailer_ids
        accepted by sendMpmTemplate - with title and availability, paged by limit and offset.
        Read-only.

        API operation: whatsapp.listCatalogProducts (GET)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param limit: (Optional) Page size. Default: 50
        :param offset: (Optional) Number of products to skip. Default: 0
        :returns: struct|array Object with total and records; each record has retailer_id, title,
            availability and catalog_id
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.listCatalogProducts",
            {
                "list_id": list_id,
                "limit": limit,
                "offset": offset,
            },
        )

        return result

    async def send_audio(
        self,
        *,
        list_id: int | str,
        to: str,
        audio_base64: str,
        mime_type: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session audio message (aac, amr, mp3, m4a or ogg) inside the 24-hour
        customer-care window.

        Sends a WhatsApp session audio message (aac, amr, mp3, m4a or ogg) inside the 24-hour
        customer-care window. Uploads audio_base64 to Meta media then sends type=audio. mime_type is
        required unless audio_base64 is a data:audio/...;base64 URL. Max decoded size 16MB. Does not
        trigger automations.

        API operation: whatsapp.sendAudio (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param audio_base64: Audio bytes as base64, or a data:audio/...;base64,... string. The
            type must be written without parameters such as codecs=opus
        :param mime_type: (Optional if data URL) audio/aac, audio/amr, audio/mpeg, audio/mp4 or
            audio/ogg, without parameters such as codecs=opus
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id, media_id and
            response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Could not create temp file for media / Could not write temp media file
            - 206: Audio exceeds maximum size of 16777216 bytes / Invalid audio_base64 / Invalid
              phone_number_id for this list WhatsApp business
            - 304: Missing audio_base64 / Missing mime_type / Missing recipient phone number / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported audio type: %s
            - 21003: Failed to send WhatsApp audio message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendAudio",
            {
                "list_id": list_id,
                "to": to,
                "audio_base64": audio_base64,
                "mime_type": mime_type,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def send_document(
        self,
        *,
        list_id: int | str,
        to: str,
        document_base64: str,
        mime_type: str | NotGiven = NOT_GIVEN,
        caption: str | NotGiven = NOT_GIVEN,
        filename: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session document (PDF, TXT, DOC/DOCX, XLS/XLSX or PPT/PPTX) inside the
        24-hour customer-care window.

        Sends a WhatsApp session document (PDF, TXT, DOC/DOCX, XLS/XLSX or PPT/PPTX) inside the
        24-hour customer-care window. Uploads document_base64 to Meta media then sends
        type=document. Max decoded size 16MB. Does not trigger automations.

        API operation: whatsapp.sendDocument (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param document_base64: Document bytes as base64, or a data:<type>;base64,... string
        :param mime_type: (Optional) application/pdf, text/plain, application/msword,
            application/vnd.openxmlformats-officedocument.wordprocessingml.document,
            application/vnd.ms-excel,
            application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,
            application/vnd.ms-powerpoint or
            application/vnd.openxmlformats-officedocument.presentationml.presentation. If missing, the
            type of the data URL is used, otherwise application/pdf
        :param caption: (Optional) Caption shown with the document
        :param filename: (Optional) Filename shown in WhatsApp. Characters other than unaccented
            letters, digits, dots, hyphens and underscores are replaced with underscores, and the
            extension of the document type is added when it is missing. If missing, the recipient sees
            a generated name, so it is best to send it
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id, media_id and
            response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Could not create temp file for document / Could not write temp document file
            - 206: Document exceeds maximum size of 16777216 bytes / Invalid document_base64 /
              Invalid phone_number_id for this list WhatsApp business
            - 304: Missing document_base64 / Missing recipient phone number / WhatsApp not
              configured for this list (missing access token) / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported document type: %s
            - 21003: Failed to send WhatsApp document message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendDocument",
            {
                "list_id": list_id,
                "to": to,
                "document_base64": document_base64,
                "mime_type": mime_type,
                "caption": caption,
                "filename": filename,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def send_image(
        self,
        *,
        list_id: int | str,
        to: str,
        image_base64: str,
        mime_type: str | NotGiven = NOT_GIVEN,
        caption: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session image inside the 24-hour customer-care window.

        Sends a WhatsApp session image inside the 24-hour customer-care window. Uploads image_base64
        to Meta media then sends type=image. mime_type is required unless image_base64 is a
        data:image/...;base64 URL. Max decoded size 5MB. Does not trigger automations.

        API operation: whatsapp.sendImage (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param image_base64: Image bytes as base64, or a data:image/...;base64,... string
        :param mime_type: (Optional if data URL) image/jpeg, image/png, image/webp, or image/gif
        :param caption: (Optional) Caption shown with the image
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id, media_id and
            response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Could not create temp file for image / Could not write temp image file
            - 206: Image exceeds maximum size of 5242880 bytes / Invalid image_base64 / Invalid
              phone_number_id for this list WhatsApp business
            - 304: Missing image_base64 / Missing mime_type / Missing recipient phone number / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported image type: %s
            - 21003: Failed to send WhatsApp image message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendImage",
            {
                "list_id": list_id,
                "to": to,
                "image_base64": image_base64,
                "mime_type": mime_type,
                "caption": caption,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def send_message(
        self,
        *,
        list_id: int | str,
        to: str,
        type: str | NotGiven = NOT_GIVEN,
        body: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session (free-form text) message through Meta Cloud API.

        Sends a WhatsApp session (free-form text) message through Meta Cloud API. Allowed only
        inside the 24-hour customer-care window that opens with the customer's last message; outside
        it Meta refuses with error 131047, returned here as code 21001 - send an approved template
        instead. Only type text is supported. Does not trigger automations.

        API operation: whatsapp.sendMessage (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param type: (Optional) Message type. Only "text" is supported; empty means text, anything
            else is refused with code 21002
        :param body: The text to send. Required in effect: an empty or blank body is refused with
            code 304
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id and response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Invalid response from WhatsApp send API
            - 206: Invalid phone_number_id for this list WhatsApp business
            - 304: Missing message body / Missing recipient phone number / WhatsApp not configured
              for this list (missing access token) / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported WhatsApp message type: %s (only text is supported)
            - 21003: Failed to send WhatsApp message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendMessage",
            {
                "list_id": list_id,
                "to": to,
                "type": type,
                "body": body,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def send_mpm_template(
        self,
        *,
        list_id: int | str,
        to: str,
        template_name: str,
        template_language: str | NotGiven = NOT_GIVEN,
        product_retailer_ids: Sequence[Any] | Mapping[str, Any] | NotGiven = NOT_GIVEN,
        section_title: str | None | NotGiven = NOT_GIVEN,
        thumbnail_product_retailer_id: str | None | NotGiven = NOT_GIVEN,
        body_params: Sequence[Any] | Mapping[str, Any] | NotGiven = NOT_GIVEN,
        phone_number_id: str | None | NotGiven = NOT_GIVEN,
        header_text: str | None | NotGiven = NOT_GIVEN,
        footer_text: str | None | NotGiven = NOT_GIVEN,
        abonat_id: int | None | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp multi-product (MPM) template message through Meta Cloud API with the given
        product_retailer_ids (NewsMAN product ids / Meta content ids).

        Sends a WhatsApp multi-product (MPM) template message through Meta Cloud API with the given
        product_retailer_ids (NewsMAN product ids / Meta content ids). Unknown ids are dropped
        against the catalog cache; nothing left after the filter is an error. Does not read cart
        data and does not trigger automations.

        API operation: whatsapp.sendMpmTemplate (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param template_name: WhatsApp template name
        :param template_language: (Optional) Template language code. Default: ro
        :param product_retailer_ids: Array of product retailer ids to show (NewsMAN product ids /
            Meta content ids). Required in effect: empty is refused with code 304; ids unknown to the
            catalog cache are dropped, and at most 30 are sent
        :param section_title: (Optional) Title of the product section
        :param thumbnail_product_retailer_id: (Optional) Retailer id of the product shown as the
            message thumbnail
        :param body_params: (Optional) Ordered array of body variable values ({{1}}, {{2}} or
            named). If empty and abonat_id is set, values are resolved from the stored mapping
        :param phone_number_id: (Optional) Meta phone_number_id. If missing, uses the list default
            or the first available number
        :param header_text: (Optional) Text for the header component (if the template allows it)
        :param footer_text: (Optional) Text for the footer component (if the template allows it)
        :param abonat_id: (Optional) Subscriber ID. If body_params is empty, values are resolved
            from the template mapping
        :returns: struct|array Object with message_id, phone_number_id, product_retailer_ids (the
            ids actually sent, after the catalog filter) and response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: product_retailer_ids must be an array
            - 121: No such subscriber with ID: %s
            - 203: Failed to send WhatsApp MPM template message
            - 206: Invalid phone_number_id for this list WhatsApp business
            - 304: Missing product_retailer_ids / Missing recipient phone number / Missing
              template_name / ...
            - 21004: WhatsApp marketing messages stopped for this recipient

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendMpmTemplate",
            {
                "list_id": list_id,
                "to": to,
                "template_name": template_name,
                "template_language": template_language,
                "product_retailer_ids": product_retailer_ids,
                "section_title": section_title,
                "thumbnail_product_retailer_id": thumbnail_product_retailer_id,
                "body_params": body_params,
                "phone_number_id": phone_number_id,
                "header_text": header_text,
                "footer_text": footer_text,
                "abonat_id": abonat_id,
            },
        )

        return result

    async def send_sticker(
        self,
        *,
        list_id: int | str,
        to: str,
        sticker_base64: str,
        mime_type: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session sticker (WebP) inside the 24-hour customer-care window.

        Sends a WhatsApp session sticker (WebP) inside the 24-hour customer-care window. Uploads
        sticker_base64 to Meta media then sends type=sticker. Max decoded size 500KB. Does not
        trigger automations.

        API operation: whatsapp.sendSticker (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param sticker_base64: WebP bytes as base64, or a data:image/webp;base64,... string
        :param mime_type: (Optional) Only image/webp, which is also the default
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id, media_id and
            response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Could not create temp file for media / Could not write temp media file
            - 206: Invalid phone_number_id for this list WhatsApp business / Invalid sticker_base64
              / Sticker exceeds maximum size of 512000 bytes
            - 304: Missing recipient phone number / Missing sticker_base64 / WhatsApp not configured
              for this list (missing access token) / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported sticker type: %s
            - 21003: Failed to send WhatsApp sticker message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendSticker",
            {
                "list_id": list_id,
                "to": to,
                "sticker_base64": sticker_base64,
                "mime_type": mime_type,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def send_template(
        self,
        *,
        list_id: int | str,
        to: str,
        template_name: str,
        template_language: str | NotGiven = NOT_GIVEN,
        body_params: Sequence[Any] | Mapping[str, Any] | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
        header_text: str | NotGiven = NOT_GIVEN,
        footer_text: str | NotGiven = NOT_GIVEN,
        abonat_id: int | str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp template message through Meta Cloud API.

        Sends a WhatsApp template message through Meta Cloud API. Does not trigger automations.

        API operation: whatsapp.sendTemplate (POST)

        :param list_id: The ID of the list with WhatsApp configured
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param template_name: Name of the approved WhatsApp template in Meta
        :param template_language: (Optional) Template language code. Default: ro
        :param body_params: (Optional) Ordered array of body variable values ({{1}}, {{2}} or
            named). If empty and abonat_id is set, values are resolved from the stored mapping
        :param phone_number_id: (Optional) Meta phone_number_id. If missing, uses the list default
            or the first available number
        :param header_text: (Optional) Text for the header component (if the template allows it)
        :param footer_text: (Optional) Text for the footer component (if the template allows it)
        :param abonat_id: (Optional) Subscriber ID. If body_params is empty, values are resolved
            from the template mapping
        :returns: struct|array Object with success, message_id, phone_number_id and response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: body_params entries must be scalar values / body_params must be an array
            - 121: No such subscriber with ID: %s
            - 203: Invalid response from WhatsApp send API
            - 206: Invalid phone_number_id for this list WhatsApp business
            - 304: Missing recipient phone number / Missing template_name / WhatsApp not configured
              for this list (missing access token) / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21003: Failed to send WhatsApp template message
            - 21004: WhatsApp marketing messages stopped for this recipient

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendTemplate",
            {
                "list_id": list_id,
                "to": to,
                "template_name": template_name,
                "template_language": template_language,
                "body_params": body_params,
                "phone_number_id": phone_number_id,
                "header_text": header_text,
                "footer_text": footer_text,
                "abonat_id": abonat_id,
            },
        )

        return result

    async def send_video(
        self,
        *,
        list_id: int | str,
        to: str,
        video_base64: str,
        mime_type: str | NotGiven = NOT_GIVEN,
        caption: str | NotGiven = NOT_GIVEN,
        phone_number_id: str | NotGiven = NOT_GIVEN,
    ) -> list[Any] | dict[str, Any]:
        """Sends a WhatsApp session video (mp4 or 3gpp with H.264 video and AAC audio) inside the
        24-hour customer-care window.

        Sends a WhatsApp session video (mp4 or 3gpp with H.264 video and AAC audio) inside the
        24-hour customer-care window. Uploads video_base64 to Meta media then sends type=video.
        mime_type is required unless video_base64 is a data:video/...;base64 URL. Max decoded size
        16MB. Meta doesn't accept HEVC/H.265 video; it is refused before the upload when it is
        detected. Does not trigger automations.

        API operation: whatsapp.sendVideo (POST)

        :param list_id: The ID of the list from which to identify the SMTP account
        :param to: Recipient phone number (digits only; non-digits are stripped)
        :param video_base64: Video bytes as base64, or a data:video/...;base64,... string
        :param mime_type: (Optional if data URL) video/mp4 or video/3gpp
        :param caption: (Optional) Caption shown with the video
        :param phone_number_id: (Optional) Meta phone_number_id to send from. If missing, uses the
            list default or the first available number
        :returns: struct|array Object with success, message_id, phone_number_id, media_id and
            response
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: Could not create temp file for media / Could not write temp media file
            - 206: Invalid phone_number_id for this list WhatsApp business / Invalid video_base64 /
              Video exceeds maximum size of 16777216 bytes
            - 304: Missing mime_type / Missing recipient phone number / Missing video_base64 / ...
            - 21001: WhatsApp 24-hour customer care window is closed; send an approved template
              instead
            - 21002: Unsupported video type: %s / WhatsApp rejects HEVC/H.265 video (Meta 131053).
              Re-encode as H.264/AAC in an MP4 or 3GP container before send.
            - 21003: Failed to send WhatsApp video message

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.sendVideo",
            {
                "list_id": list_id,
                "to": to,
                "video_base64": video_base64,
                "mime_type": mime_type,
                "caption": caption,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def set_default_phone_number(
        self,
        *,
        list_id: int | str,
        phone_number_id: str,
    ) -> list[Any] | dict[str, Any]:
        """Sets the default WhatsApp phone number for a list.

        Sets the default WhatsApp phone number for a list. Send an empty phone_number_id to clear
        the preference.

        API operation: whatsapp.setDefaultPhoneNumber (POST)

        :param list_id: The ID of the list for which to set the default phone number
        :param phone_number_id: Meta phone_number_id from the available numbers. Empty string
            clears the preference
        :returns: struct|array The updated configuration (same shape as getDefaultPhoneNumber)
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 206: Invalid phone_number_id for this list WhatsApp business

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.setDefaultPhoneNumber",
            {
                "list_id": list_id,
                "phone_number_id": phone_number_id,
            },
        )

        return result

    async def set_template_mapping(
        self,
        *,
        list_id: int | str,
        template_name: str,
        body_params: Sequence[Any] | Mapping[str, Any],
    ) -> list[Any] | dict[str, Any]:
        """Creates or updates the variable mapping for a WhatsApp template.

        API operation: whatsapp.setTemplateMapping (POST)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :param body_params: Ordered array of mapping keys for {{1}}, {{2}}, ... (e.g. firstname,
            coupon_code). See getMappingOptions
        :returns: struct|array The saved mapping document
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: body_params entries must be scalar values / body_params must be an array
            - 304: Missing template_name / WhatsApp not configured for this list (missing
              business_id)

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.setTemplateMapping",
            {
                "list_id": list_id,
                "template_name": template_name,
                "body_params": body_params,
            },
        )

        return result

    async def template(
        self,
        *,
        list_id: int | str,
        template_name: str,
    ) -> list[Any] | dict[str, Any]:
        """Returns one WhatsApp template by name.

        API operation: whatsapp.template (GET)

        :param list_id: The ID of the list with WhatsApp configured
        :param template_name: Exact Meta template name
        :returns: struct|array The template object
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: WhatsApp template API error: %s
            - 202: No such WhatsApp template: %s
            - 304: Missing template_name / WhatsApp not configured for this list (missing access
              token) / WhatsApp not configured for this list (missing business_id)

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.template",
            {
                "list_id": list_id,
                "template_name": template_name,
            },
        )

        return result

    async def templates(
        self,
        *,
        list_id: int | str,
        status: str | NotGiven = NOT_GIVEN,
    ) -> list[Any]:
        """Returns WhatsApp templates from Meta for a list.

        API operation: whatsapp.templates (GET)

        :param list_id: The ID of the list with WhatsApp configured
        :param status: (Optional) Status filter (e.g. approved, pending, rejected). `all`, empty,
            `false` or `null` means no filter. Default: all
        :returns: An array of templates
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 203: WhatsApp template API error: %s
            - 304: WhatsApp not configured for this list (missing access token) / WhatsApp not
              configured for this list (missing business_id)

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] = await self._caller.call(
            "whatsapp.templates",
            {
                "list_id": list_id,
                "status": status,
            },
        )

        return result

    async def update_template_draft(
        self,
        *,
        list_id: int | str,
        template_name: str,
        draft: Sequence[Any] | Mapping[str, Any],
    ) -> list[Any] | dict[str, Any]:
        """Creates or updates local draft metadata for a WhatsApp template.

        API operation: whatsapp.updateTemplateDraft (POST)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :param draft: Hash array with draft metadata. Allowed keys: header_type, header_asset_id,
            header_text, body_params (array), footer_text, template_language, coupon_id, notes
        :returns: struct|array The saved draft document
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: body_params entries must be scalar values / body_params must be an array / draft
              must be an array
            - 304: Missing template_name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.updateTemplateDraft",
            {
                "list_id": list_id,
                "template_name": template_name,
                "draft": draft,
            },
        )

        return result

    async def upsert_template_draft(
        self,
        *,
        list_id: int | str,
        template_name: str,
        draft: Sequence[Any] | Mapping[str, Any],
    ) -> list[Any] | dict[str, Any]:
        """Compatibility alias for updateTemplateDraft.

        Compatibility alias for updateTemplateDraft. Creates/updates local draft metadata for a
        WhatsApp template

        API operation: whatsapp.upsertTemplateDraft (POST)

        :param list_id: The list ID
        :param template_name: WhatsApp template name
        :param draft: Hash array with draft metadata (same keys as updateTemplateDraft)
        :returns: struct|array The saved draft document
        :raises ApiError: When NewsMAN refuses the call. Codes of this operation:

            - 101: Not allowed for list_id = %s / No such list with ID: %s
            - 108: List %s has been deleted / Not allowed for list_id = %s
            - 12: body_params entries must be scalar values / body_params must be an array / draft
              must be an array
            - 304: Missing template_name

        :raises NewsmanError: For every other failure (network, unexpected response, bad input)
        """
        result: list[Any] | dict[str, Any] = await self._caller.call(
            "whatsapp.upsertTemplateDraft",
            {
                "list_id": list_id,
                "template_name": template_name,
                "draft": draft,
            },
        )

        return result


class AsyncApis:
    """One object per API namespace. The client carries them all."""

    #: A/B test campaigns and variants.
    abtest: AsyncAbtestApi
    #: Automation workflows and their statistics.
    automation: AsyncAutomationApi
    #: Coupon sets and codes.
    coupons: AsyncCouponsApi
    #: Exports and downloadable reports.
    download: AsyncDownloadApi
    #: Draft campaigns.
    draft: AsyncDraftApi
    #: Product feeds and product groups.
    feeds: AsyncFeedsApi
    #: Bulk subscriber imports.
    import_: AsyncImportApi
    #: Third-party integrations.
    integration: AsyncIntegrationApi
    #: Subscriber lists - creation, properties and removal.
    list: AsyncListApi
    #: Campaigns and their delivery statistics.
    newsletter: AsyncNewsletterApi
    #: Remarketing sites, events and orders.
    remarketing: AsyncRemarketingApi
    #: Subscriber segments within a list.
    segment: AsyncSegmentApi
    #: SMS campaigns and credits.
    sms: AsyncSmsApi
    #: Individual subscribers within a list.
    subscriber: AsyncSubscriberApi
    #: Transactional email sending and its account.
    transactional: AsyncTransactionalApi
    #: List webhooks (NewsMAN to your endpoint).
    webhook: AsyncWebhookApi
    #: WhatsApp template messaging.
    whatsapp: AsyncWhatsappApi

    def _init_apis(self, caller: AsyncApiCaller) -> None:
        self.abtest = AsyncAbtestApi(caller)
        self.automation = AsyncAutomationApi(caller)
        self.coupons = AsyncCouponsApi(caller)
        self.download = AsyncDownloadApi(caller)
        self.draft = AsyncDraftApi(caller)
        self.feeds = AsyncFeedsApi(caller)
        self.import_ = AsyncImportApi(caller)
        self.integration = AsyncIntegrationApi(caller)
        self.list = AsyncListApi(caller)
        self.newsletter = AsyncNewsletterApi(caller)
        self.remarketing = AsyncRemarketingApi(caller)
        self.segment = AsyncSegmentApi(caller)
        self.sms = AsyncSmsApi(caller)
        self.subscriber = AsyncSubscriberApi(caller)
        self.transactional = AsyncTransactionalApi(caller)
        self.webhook = AsyncWebhookApi(caller)
        self.whatsapp = AsyncWhatsappApi(caller)
