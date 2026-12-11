


`https://web.vasketur.dk/DB0085/Default.aspx` is the login page.

`https://web.vasketur.dk/DB0085/Booking/BookingMain.aspx` is the My Page page. It can be visited direcly as long as the user it logged in.

`https://web.vasketur.dk/DB0085/Booking/BookingCalendar.aspx` it needs to be accessed via the `<a id="LinkBooking">` element via a postback. `javascript:__doPostBack('ctl00$LinkBooking','')`

`https://web.vasketur.dk/DB0085/Booking/MachineGroup.aspx` views the selection of a machine for a given calendar slot that the user has selected. Like the calendar it needs to be accessed only via clicking the calendar slot. The site can be accessed via the link afterwards, as long as the url has first been accessed via the calendar slot postback. 


`https://web.vasketur.dk/DB0085/Machine/MachineGroupStat.aspx` is the status page. It can be visited direcly as long as the user it logged in.

`https://web.vasketur.dk/DB0085/ELS_DEB/LoadBalance.aspx` is the balance/saldo page. It can be visited direcly as long as the user it logged in.