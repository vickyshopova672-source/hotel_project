import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { type Reservation, reservations } from "./api";
import { detailsInput, detailsValues } from "./details";
import { DetailsFields } from "./DetailsFields";

/** Changes everything but the rooms, which are changed one by one. */
export function ReservationForm(props: { reservation: Reservation; onClose: () => void }) {
  const { t } = useTranslation();
  const { reservation, onClose } = props;
  const form = useForm({
    initialValues: detailsValues(reservation),
    validate: { client: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={t("reservations.editTitle", { number: reservation.number })}
      form={form}
      onClose={onClose}
      onSubmit={(values) => reservations.update(reservation.id, detailsInput(values))}
    >
      <DetailsFields form={form} reservation={reservation} isInquiry={reservation.status === "inquiry"} />
    </FormModal>
  );
}
