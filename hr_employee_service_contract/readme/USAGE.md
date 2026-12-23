Since Odoo 19 the contract is part of the versions of the employee: each
version has its own contract dates, in the *Payroll* tab of the employee
form. Fill them in as follows:

- **Hiring**: set the contract start date to the first day of work. It
  becomes the *Start Date* of the service.
- **Change of salary, job or working schedule**: create a new version of the
  employee and keep the same contract dates. The service is not interrupted.
- **Trial period or fixed-term contract**: set the contract end date. The
  length of service is counted until today while that date is not reached.
  If the contract becomes permanent, clear the end date.
- **Departure**: set the contract end date to the last day of work, or let
  the departure wizard set it. It becomes the *Termination Date* of the
  service.
- **Rehiring**: create a new contract for the same employee.

The *Start Date* and the *Termination Date* of the service are read from the
contracts, so they cannot be edited in the service information. An employee
without a contract start date has no length of service.
